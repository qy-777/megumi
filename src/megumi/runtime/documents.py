"""Strict YAML decoding shared by all world sources."""
import yaml


class _SingleLoader(yaml.SafeLoader):
    def construct_mapping(self,node,deep=False):
        value=super().construct_mapping(node,deep)
        if len(value)!=len(node.value):
            raise ValueError('duplicate YAML key')
        return value


# An assembled world (and its standalone YAML export) can use the full
# module budget. Keep the tighter ceiling on individual source fragments.
DOCUMENT_LIMIT = 64000
PART_LIMIT = 32000


def decode(raw,label='YAML',*,limit=DOCUMENT_LIMIT):
    try:
        return _decode(raw, limit)
    except (yaml.YAMLError,ValueError,TypeError,RecursionError) as exc:
        raise ValueError(f'{label}: {exc}') from exc


def _decode(raw, limit=DOCUMENT_LIMIT):
    if len(raw)>limit or any(isinstance(e,yaml.AliasEvent) for e in yaml.parse(raw)):
        raise ValueError(f'YAML exceeds {limit} characters or uses aliases')
    obj=yaml.load(raw,Loader=_SingleLoader)
    if not isinstance(obj,dict):
        raise ValueError('expected YAML mapping')
    return obj
