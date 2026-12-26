"""Local author diagnostics. The SDK compiles first. Static diagnostics run separately."""
import argparse
import json
from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from megumi.worldkit import compile_institutions, EvidenceHost

ROOT = Path(__file__).resolve().parent


def pairs(items):
    obj = {}
    for k, v in items:
        if k in obj:
            raise ValueError(f"JSON 重复键 {k!r}，请保留唯一声明")
        obj[k] = v
    return obj


def read(path, digest=None):
    raw = path.read_bytes()
    if digest and sha256(raw).hexdigest() != digest:
        raise ValueError("frozen input digest mismatch")
    return json.loads(raw, object_pairs_hook=pairs)


def pointer(*parts):
    return "/" + "/".join(str(p).replace("~","~0").replace("/","~1") for p in parts)


def locate(doc, exc):
    raw = str(exc)
    actions = doc.get("actions", [])
    inst = doc.get("institutions", {})
    rules = inst.get("rules", {})
    base = "/institutions/rules/"
    if "重复" in raw or "repeated institutional action" in raw:
        groups = defaultdict(list)
        for group in ("actions","people","places","resources"):
            for i,row in enumerate(doc.get(group, [])):
                if type(row.get("id")) is int:
                    groups[group,row["id"]].append(pointer(group,i,"id"))
        for name,r in rules.items():
            if type(r.get("action")) is int:
                groups["rules",r["action"]].append(base+name+"/action")
        for (_,key),paths in groups.items():
            if len(paths)>1:
                yield f"编号 {key} 冲突："+" 与 ".join(paths)
    if "unknown post" in raw:
        for name,r in rules.items():
            path = base+name
            for at,item in [(path,r)]+[(path+f"/requires/{i}",s) for i,s in enumerate(r.get("requires",[]))]:
                if "post" not in item:
                    continue
                org = item["org"]
                posts = inst["organizations"].get(org,{}).get("posts",{})
                if item["post"] not in posts:
                    yield f"{at}/post 引用 {item['post']!r}，请核对 /institutions/organizations/{org}/posts，已声明 {sorted(posts)}"
    if "zero-effect intents" in raw:
        # Test only suspect keys, never save or execute a modified document.
        for i,a in enumerate(actions):
            for key in ("changes","assetFee","set_state","effects","add","spend","grant","revoke"):
                if key not in a:
                    continue
                tmp=deepcopy(doc)
                del tmp["actions"][i][key]
                try:
                    compile_institutions(tmp)
                except (ValueError,TypeError,KeyError):
                    status="疑似额外写入，仍有其他错误"
                else:
                    status="额外写入，单独移除此字段后编译通过"
                yield f"{pointer('actions',i,key)}（行动 {a.get('id')}）{status}"
    if hasattr(exc,"errors"):
        for e in exc.errors():
            yield pointer("institutions",*e["loc"])+" "+e["msg"]


def authority_diagnostics(doc,menu):
    """Overapproximate possible signers. Only a deficient union proves impossibility."""
    from itertools import combinations
    inst=doc["institutions"]
    rules=inst["rules"]
    holders=defaultdict(set)
    grants=defaultdict(set)
    for org,group in inst.get("organizations",{}).items():
        for post,person in group.get("posts",{}).items():
            if person is not None:
                holders[org,post].add(person)
    for rule in rules.values():
        if rule["op"]=="appoint":
            holders[rule["org"],rule["post"]].add(rule["target"])
        elif rule["op"]=="delegate":
            grants[rule["permission"],rule["org"],rule["post"]].add(rule["target"])
    owners=defaultdict(set)
    for role,choices in menu.items():
        for desc in choices.values():
            if desc["kind"]=="task":
                owners[desc["index"]].add(role)
    indices={a["id"]:i for i,a in enumerate(doc["actions"])}
    for key,r in sorted(rules.items()):
        path=pointer("institutions","rules",key)
        index=indices[r["action"]]
        slots=[]
        requirements=r.get("requires",[])
        if r["op"] in ("delegate","revoke"):
            requirements=[r]
        for i,slot in enumerate(requirements):
            source=path+f"/requires/{i}" if "requires" in r else path
            if "person" in slot:
                possible={slot["person"]}
                detail=dict(person=slot["person"])
            else:
                org,post=slot["org"],slot["post"]
                direct=holders[org,post]
                agents=grants[key,org,post] if slot.get("delegable") and direct else set()
                possible=direct|agents
                detail=dict(post=pointer("institutions","organizations",org,"posts",post),
                            initial_or_appointed=sorted(direct),delegates=sorted(agents))
            slots.append(dict(source=source,candidates=sorted(possible & owners[index]),**detail))
        # Hall's condition, at most 12 requirements. No ordering or settlement simulation.
        for size in range(1,len(slots)+1):
            witness=None
            for group in combinations(slots,size):
                available=set().union(*(x["candidates"] for x in group))
                if len(available)<size:
                    witness=group
                    break
            if witness:
                yield dict(code="NO_DISTINCT_SIGNERS",rule=key,operation=r["op"],
                           action=r["action"],owners_path=pointer("actions",index,"owners"),
                           owners=sorted(owners[index]),required=size,available=sorted(available),
                           requirements=list(witness))
                break



def preflight(doc):
    try:
        w,_,menu,_ = compile_institutions(doc)
    except ValueError as ex:
        try:
            hints=list(locate(doc,ex))
        except (KeyError,AttributeError,TypeError,IndexError,ValueError):
            hints=[]
        return dict(ok=False,compiled=False,field=getattr(ex,"field",None),hints=hints,compiler=str(ex))
    diagnostics=list(authority_diagnostics(doc,menu))
    return dict(ok=not diagnostics,compiled=True,config=w.config_hash,diagnostics=diagnostics,
                hints=[f"{e['rule']} 永久缺少可授权签署人，检查 {e['owners_path']} 与签署要求" for e in diagnostics])


def inputs():
    return read(ROOT/"person.json"),read(ROOT/"person-plan.json")


def tutorial():
    d,case=inputs()
    batches=deepcopy(case["batches"])
    batches[4]["plans"].update(r1=["idle"],r4=["idle"])
    for label,slot in [("person",{"person":"r1"}),("post",{"org":"team","post":"lead"})]:
        doc=deepcopy(d)
        doc["institutions"]["rules"]["sign"]["requires"][0]=slot
        world,*_=compile_institutions(doc)
        host=EvidenceHost(world,case["seed"])
        for batch in batches:
            host.advance(**batch)
        proof=host.audit(authorized=True)
        assert EvidenceHost.verify(world,proof,authorized=True,trusted_digest=proof["digest"])
        journal=proof["payload"]["journal"]
        yield dict(mode=label,config=world.config_hash,step5=journal[5],step7=journal[7],fp=host.fingerprint)


def negative():
    d,_=inputs()
    for path,value,other in [
        ("/actions/1/id",1,"/actions/0/id"),
        ("/institutions/rules/sign/requires/0/post","missing","/institutions/organizations/team/posts"),
        ("/actions/5/changes",{"self":{"s0":1}},"单独移除"),
        ("/institutions/obligations/job/amount",-1,"amount"),
        ("/institutions/rules/cancel/action",11,"/institutions/rules/sign/action")]:
        doc=deepcopy(d)
        doc["institutions"]["rules"]["sign"]["requires"][0]={"org":"team","post":"lead"}
        cursor=doc
        parts=path.split("/")[1:]
        for k in parts[:-1]:
            cursor=cursor[int(k) if k.isdigit() else k]
        cursor[parts[-1]]=value
        before=deepcopy(doc)
        result=preflight(doc)
        assert not result["ok"] and doc==before and any(path in h and other in h for h in result["hints"]),result
        yield result


if __name__=="__main__":
    if version("megumi-engine")!="2.3.0":
        raise SystemExit("requires megumi-engine 2.3.0")
    p=argparse.ArgumentParser()
    p.add_argument("source",help="demo, test or JSON file")
    arg=p.parse_args().source
    try:
        if arg in ("demo","test"):
            rows=list(tutorial())
            assert [r["step7"]["entries"][0][2] for r in rows]==["refund","pay"]
            result={"ok":True,"runs":rows}
            if arg=="test":
                result["rejections"]=list(negative())
        else:
            result=preflight(read(Path(arg)))
    except (OSError,ValueError,AssertionError) as ex:
        result=dict(ok=False,error=str(ex))
    print(json.dumps(result,indent=2,ensure_ascii=False))
    raise SystemExit(0 if result["ok"] else 1)
