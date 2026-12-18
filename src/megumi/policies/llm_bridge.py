"""Request-scoped compatible chat transport."""
import asyncio
from dataclasses import dataclass
from megumi.kernel.sandbox import effective, SandboxLimitError
import json
import time
import math
import re
from megumi.kernel.guards import llm_fix_pack

PRESETS = dict(ollama=('http://localhost:11434/v1','qwen2.5:7b'),
               openai=('https://api.openai.com/v1','gpt-4o-mini'),
               deepseek=('https://api.deepseek.com/v1','deepseek-chat'),
               openrouter=('https://openrouter.ai/api/v1','openai/gpt-4o-mini'),
               custom=('', ''))


@dataclass
class CallBudget:
    calls: int = 64
    tokens: int = 64000
    limiter: object = None
    parent: object = None
    usage: int = 0
    requests: int = 0
    reported: int = 0
    # A local seat may debit a shared episode envelope while reporting usage
    # to its own segment only. Chain parents share limits, not measurements.
    meter: object = None

    def requested(self):
        self.requests+=1
        if self.meter is not None:
            self.meter.requested()

    def consumed(self, count):
        self.reported+=1
        self.usage+=count
        if self.meter is not None:
            self.meter.consumed(count)


    @property
    def known(self):
        return self.reported == self.requests

    def reserve(self, messages, output_limit=96):
        # Conservative byte envelope for tokenizers without a local counter.
        limit=len(json.dumps(messages,ensure_ascii=False).encode())+64+output_limit
        if self.calls<1 or self.tokens<limit:
            return False
        if self.parent is not None and not self.parent.reserve(messages,output_limit):
            return False
        self.calls-=1
        self.tokens-=limit
        return True


def valuation_schema(keys):
    if isinstance(keys,(tuple,list)):
        if any(type(k) is not str for k in keys) or len(set(keys))!=len(keys):
            raise ValueError('expected distinct valuation names')
        keys = {k:{} for k in keys}
    if not isinstance(keys,dict) or len(keys)>16:
        raise ValueError('expected at most 16 valuation items')
    out = {}
    for k, spec in keys.items():
        if (not isinstance(k,str) or not re.fullmatch('[a-zA-Z][a-zA-Z0-9_]{0,31}',k)
                or not isinstance(spec,dict) or spec.keys()-{'description','minimum','maximum'}):
            raise ValueError('invalid valuation definition')
        text = spec.get('description','')
        if not isinstance(text,str) or len(text)>256:
            raise ValueError('invalid valuation description')
        for key in ('minimum','maximum'):
            if key in spec and (type(spec[key]) not in (int,float) or not -math.inf<spec[key]<math.inf):
                raise ValueError('invalid valuation bounds')
        if spec.get('minimum',-math.inf)>spec.get('maximum',math.inf):
            raise ValueError('reversed valuation bounds')
        out[k]=dict(spec)
    return out


def checked_valuations(data, schema):
    if 'valuations' in data and not schema:
        raise ValueError('valuations disabled')
    notes = data.get('valuations',{})
    if type(notes) is not dict or notes.keys()-set(schema or {}):
        raise ValueError('unknown valuation')
    for item, value in notes.items():
        spec = schema[item]
        if (type(value) not in (int,float) or not -math.inf<value<math.inf
                or value<spec.get('minimum',-math.inf) or value>spec.get('maximum',math.inf)):
            raise ValueError('invalid valuation')
    return dict(notes)


def checked_utterances(data, info, secrets=()):
    """Return a detached list bound to the submitted canonical plan."""
    if 'utterances' not in data:
        return []
    allowed = info.get('speech_actions')
    entries, plan = data['utterances'], data['actions']
    if allowed is None or type(entries) is not list or type(plan) is not list:
        raise ValueError('utterances require enabled action-bound dialogue')
    seen = set()
    result = []
    remaining = 500
    for entry in entries:
        if type(entry) is not dict or entry.keys()!={'index','text'}:
            raise ValueError('utterance requires only index and text')
        index, text = entry['index'], entry['text']
        if (type(index) is not int or index in seen or not 0<=index<len(plan)
                or plan[index] not in allowed):
            raise ValueError('invalid utterance index or speech action')
        if (type(text) is not str or not text.strip() or len(text)>remaining
                or any(secret and secret in text for secret in secrets)):
            raise ValueError('invalid utterance text')
        text.encode('utf-8')
        remaining -= len(text)
        seen.add(index)
        result.append(dict(index=index,text=text))
    return result


def _unique(items):
    result = dict(items)
    if len(result)!=len(items):
        raise ValueError('duplicate response key')
    return result


def decide(info, legal, config, transport=None, *, valuations=None):
    return asyncio.run(decide_async(info,legal,config,transport,valuations=valuations))


async def decide_async(info, legal, config, transport=None, budget=None, *, valuations=None):
    if effective(False):
        raise SandboxLimitError('network_disabled','sandbox forbids external models',status=403)
    import httpx  # Only the opt-in network path needs a transport.
    budget=budget or CallBudget()
    start=time.monotonic()
    url, model=PRESETS[config.get('provider','ollama')]
    url=(config.get('base_url') or url).rstrip('/')
    key=config.get('api_key','')
    if key and (key in url or key in (config.get('model') or model) or key in config.get('system_prompt','')):
        return tuple(legal[0]),dict(rationale='密钥只能放在授权字段中',retry_count=0,
                                   fallback=True,action_probs={},latency_ms=0)
    headers={'Authorization':'Bearer '+key} if key else {}
    prompt=dict(private=info,legal_actions=legal,output={'actions':legal[0],'rationale':'一句简短的决策说明'})
    if valuations:
        prompt['valuation_items']=valuations
        prompt['valuation_rule']='Optional private numeric updates from your observations only. Omitted items retain their previous value. Return no reasoning or state edits.'
        prompt['output']=dict(actions=legal[0],valuations={})
    if hasattr(legal,'describe'):
        prompt.update(legal_actions=legal.singles,plan_space=legal.describe(),
                      rule='Pick idle alone or combine paid actions in order, respect limits per action, vector budget and mutex.')
    if info.get('probes'):
        prompt['output']['belief']={k:([1/n]*n if isinstance(n,int) else 0.5)
                                    for k,n in info['probes'].items()}
    indexed = config.get('dialogue') and 'speech_actions' in info
    if indexed:
        prompt['output'].pop('rationale',None)
        prompt['output']['utterances']=[]
        prompt['speech_rule']=('Optional utterances are objects with index (zero-based in actions) and text. '
            'Only private.speech_actions may speak. One per index, 500 characters total. '
            'Choose audience through the action only. Omit to withhold wording. '
            'Text cannot authorize a transfer. Return no reasoning.')
    elif config.get('dialogue'):
        prompt['output']['utterance']='可选公开台词'
    output_limit=config.get('max_tokens',96)
    deadline=config.get('timeout_s',4)
    sampling={'temperature':config['temperature']} if config.get('temperature') is not None else {}
    usage=0
    msg='模型没有返回合法 JSON'
    def result(actions, reason, fallback, text=None):
        return tuple(actions),dict(rationale=reason,retry_count=n,fallback=fallback,
            action_probs={},utterance=text,token_usage=usage or None,latency_ms=round(1000*(time.monotonic()-start)))
    if not key and config.get('provider','ollama') in ('openai','deepseek','openrouter'):
        n=0
        return result(legal[0],'未填写服务密钥',True)
    for n in range(3):
        try:
            messages=[dict(role='user',content=json.dumps(prompt,ensure_ascii=False,default=str))]
            if config.get('system_prompt'):
                messages.insert(0,dict(role='system',content=config['system_prompt']))
            if key and key in json.dumps(messages,ensure_ascii=False):
                return result(legal[0],'请勿在提示词中填写密钥',True)
            if not budget.reserve(messages,output_limit):
                n=max(0,n-1)
                return result(legal[0],'本局模型预算已用尽',True)
            if budget.limiter is not None:
                await budget.limiter.acquire()
            budget.requested()
            async with httpx.AsyncClient(transport=transport,timeout=deadline,follow_redirects=False,trust_env=False) as client:
                r=await client.post(url+'/chat/completions',headers=headers,json=dict(
                    model=config.get('model') or model,max_tokens=output_limit,**sampling,response_format={'type':'json_object'},
                    messages=messages))
                r.raise_for_status()
                count=(r.json().get('usage') or {}).get('total_tokens')
                if type(count) is int and count>=0:
                    budget.consumed(count)
                    usage+=count
                data=json.loads(r.json()['choices'][0]['message']['content'],object_pairs_hook=_unique)
                allowed = set(prompt['output']) | {'rationale','thought'}
                if not isinstance(data,dict) or data.keys()-allowed or {'rationale','thought'}<=data.keys():
                    raise ValueError('unexpected or disabled decision field')
                notes = checked_valuations(data, valuations)
                words = checked_utterances(data,info,(key,))
                acts,reason=data['actions'],data.get('rationale',data.get('thought','ok' if valuations or indexed else None))
                text=data.get('utterance') if config.get('dialogue') else None
                if text is not None and (not isinstance(text,str) or len(text)>500 or (key and key in text)):
                    raise ValueError('invalid text')
                if (isinstance(acts,list) and tuple(acts) in legal and isinstance(reason,str)
                        and reason.strip() and not (key and key in reason)):
                    selected,meta=result(acts,'' if valuations or indexed else reason[:240],False,text)
                    if words:
                        meta['utterances']=words
                    if valuations:
                        meta['valuations']=notes
                    if info.get('probes'):
                        meta['belief']=data.get('belief')
                    return selected,meta
        except httpx.HTTPStatusError as exc:
            msg='密钥无效或无权限' if exc.response.status_code in (401,403) else '请检查模型名称与服务地址'
            break
        except httpx.TimeoutException:
            msg='模型请求超时'
            break
        except (httpx.HTTPError,httpx.InvalidURL,UnicodeError):
            msg='无法连接，请检查 Ollama 是否启动或服务地址是否正确'
            break
        except (KeyError,IndexError,ValueError,TypeError,AttributeError,OverflowError):
            msg='请检查模型的 JSON 输出能力'
        prompt['repair']=llm_fix_pack(dict(code='illegal_bundle',field_path='actions',
            violated_invariant='select a legal bundle within budget and mutex, only enabled output fields and in-range values',
            expected_example=prompt['output']),file='decision.json')
    return result(legal[0],msg,True)
