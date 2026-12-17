"""Request-scoped compatible chat transport."""
import json
import time
import httpx
from .guards import llm_fix_pack

PRESETS = dict(ollama=('http://localhost:11434/v1','qwen2.5:7b'),
               openai=('https://api.openai.com/v1','gpt-4o-mini'),
               deepseek=('https://api.deepseek.com/v1','deepseek-chat'),
               openrouter=('https://openrouter.ai/api/v1','openai/gpt-4o-mini'),
               custom=('', ''))


def decide(info, legal, config, transport=None):
    start=time.monotonic()
    url, model=PRESETS[config.get('provider','ollama')]
    url=(config.get('base_url') or url).rstrip('/')
    key=config.get('api_key','')
    if key and (key in url or key in (config.get('model') or model)):
        return tuple(legal[0]),dict(rationale='密钥只能放在授权字段中',retry_count=0,
                                   fallback=True,action_probs={},latency_ms=0)
    headers={'Authorization':'Bearer '+key} if key else {}
    prompt=dict(private=info,legal_actions=legal,output={'actions':legal[0],'rationale':'一句简短的决策说明'})
    msg='模型没有返回合法 JSON'
    def result(actions, reason, fallback):
        return tuple(actions),dict(rationale=reason,retry_count=n,fallback=fallback,
            action_probs={},latency_ms=round(1000*(time.monotonic()-start)))
    for n in range(3):
        try:
            with httpx.Client(transport=transport,timeout=4,follow_redirects=False) as client:
                r=client.post(url+'/chat/completions',headers=headers,json=dict(
                    model=config.get('model') or model,max_tokens=96,response_format={'type':'json_object'},
                    messages=[dict(role='user',content=json.dumps(prompt,ensure_ascii=False,default=str))]))
                r.raise_for_status()
                data=json.loads(r.json()['choices'][0]['message']['content'])
                acts,reason=data['actions'],data['rationale']
                if (isinstance(acts,list) and tuple(acts) in legal and isinstance(reason,str)
                        and reason.strip() and not (key and key in reason)):
                    return result(acts,reason[:240],False)
        except httpx.HTTPStatusError as exc:
            msg='密钥无效或无权限' if exc.response.status_code in (401,403) else '请检查模型名称与服务地址'
            break
        except httpx.TimeoutException:
            msg='模型请求超时'
            break
        except (httpx.HTTPError,httpx.InvalidURL,UnicodeError):
            msg='无法连接，请检查 Ollama 是否启动或服务地址是否正确'
            break
        except (KeyError,IndexError,ValueError,TypeError):
            msg='请检查模型的 JSON 输出能力'
        prompt['repair']=llm_fix_pack(dict(code='illegal_bundle',field_path='actions',
            violated_invariant='select one legal bundle within budget and mutex constraints',
            expected_example=prompt['output']),file='decision.json')
    return result(legal[0],msg,True)
