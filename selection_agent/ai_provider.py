"""Only a local deterministic test double. No HTTP client, credentials, tools or business writes."""
import asyncio
from copy import deepcopy


class ProviderFailure(Exception):
    def __init__(self,code):
        self.code=code


class LocalTestDouble:
    def __init__(self,fault='none'):
        self.fault=fault

    async def send(self,body):
        if self.fault=='timeout':
            await asyncio.sleep(61)
        errors={'rate_limit':'AI_RATE_LIMIT','auth':'AI_AUTH_FAILED','network':'AI_NETWORK_ERROR'}
        if self.fault in errors:
            raise ProviderFailure(errors[self.fault])
        if self.fault=='empty':
            return None
        summary=body['summary']
        fact=next((f for f in summary['facts'] if f['metric']=='profit'),summary['facts'][0])
        text=('模拟回复／测试替身：仅解释所选固定结果与证据；不代表实际模型服务或解释质量。'
              if summary['language']=='zh' else
              'SIMULATED REPLY / TEST DOUBLE: selected fixed facts and evidence only; no real model or quality validation.')
        value=deepcopy(fact['value']) if self.fault!='conflict' else {'display':'999999.00'}
        return {'text':text,'claims':[{'evidence_id':fact['evidence_id'],'value':value}],
            'citations':[summary['analysis_display'],fact['product'],fact['evidence_id']]}
