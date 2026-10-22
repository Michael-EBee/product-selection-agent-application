"""Read-only explanation providers; the official HTTP adapter is disabled by default."""
import asyncio
from copy import deepcopy
import json
import os

import httpx

GLM_MODEL='glm-4.7-flash'
GLM_ENDPOINT='https://open.bigmodel.cn/api/paas/v4/chat/completions'
GLM_CLIENT_TIMEOUT_SECONDS=120
GLM_429_ERROR_CODES={'1113','1302','1305','1308','1309','1310','1311','1313',
    '1314','1315','1316','1317','1318','1319','1320','1321'}


def glm_preflight(settings):
    """Presence only: no credential value, database, HTTP or service-quality claim."""
    return {'mode':settings.ai_mode,'model':GLM_MODEL,'endpoint':GLM_ENDPOINT,
        'credential_env':'ZAI_API_KEY','credential_variable_present':'ZAI_API_KEY' in os.environ,
        'send_switch_enabled':os.environ.get('SELECTION_AI_ALLOW_SEND')=='synthetic-only',
        'deadline_seconds':settings.ai_timeout_seconds,'client_timeout_seconds':GLM_CLIENT_TIMEOUT_SECONDS,
        'max_output_tokens':4096,'temperature':0.2,
        'will_send':False,'actual_requests_made':0,'supplier_access_verified':False,
        'pending':['explicit actual-call authorization','standard API key and account entitlement',
            'account rate limit and billing rules','network reachability','real response and explanation quality']}


class ProviderFailure(Exception):
    def __init__(self,code):
        self.code=code


class LocalTestDouble:
    def __init__(self,fault='none'):
        self.fault=fault

    def request_body(self,body):
        return deepcopy(body)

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


class GlmFlashProvider:
    def __init__(self,*,api_key,send_enabled=False,timeout_seconds=GLM_CLIENT_TIMEOUT_SECONDS,http_transport=None):
        self.api_key=api_key
        self.send_enabled=send_enabled
        self.timeout_seconds=timeout_seconds
        self.http_transport=http_transport
        self.usage=None
        self.response_diagnostics=None

    def request_body(self,body):
        return {'model':GLM_MODEL,'stream':False,'thinking':{'type':'disabled'},
            'response_format':{'type':'json_object'},'max_tokens':4096,'temperature':0.2,
            'messages':[{'role':'system','content':body['system']},
                {'role':'user','content':json.dumps(body['summary'],ensure_ascii=False,separators=(',',':'))}]}

    async def send(self,body):
        self.usage=None
        # Fixed categories and allowlisted codes only; no supplier text, field names or headers.
        self.response_diagnostics={'http_status':None,'finish_reason':None,
            'answer_kind':'unparsed','text_state':'uninspected','provider_error_code':None}
        if not self.send_enabled or not self.api_key:
            raise ProviderFailure('AI_NOT_CONFIGURED')
        if body.get('model')!=GLM_MODEL or body.get('summary',{}).get('input_nature')!='simulated':
            raise ProviderFailure('AI_CONTENT_BLOCKED')
        try:
            async with asyncio.timeout(self.timeout_seconds):
                async with httpx.AsyncClient(transport=self.http_transport,trust_env=False,follow_redirects=False,
                        timeout=self.timeout_seconds) as client:
                    async with client.stream('POST',GLM_ENDPOINT,json=self.request_body(body),
                            headers={'Authorization':f'Bearer {self.api_key}'}) as response:
                        self.response_diagnostics['http_status']=response.status_code
                        if response.status_code==429:
                            self.response_diagnostics['provider_error_code']='unknown'
                        content=bytearray()
                        async for chunk in response.aiter_bytes():
                            content.extend(chunk)
                            if len(content)>262144:
                                raise ProviderFailure('AI_INVALID_RESPONSE')
        except httpx.TimeoutException:
            raise TimeoutError() from None
        except httpx.HTTPError:
            raise ProviderFailure('AI_NETWORK_ERROR') from None
        if response.status_code in {401,403}:
            raise ProviderFailure('AI_AUTH_FAILED')
        if response.status_code!=200:
            try:
                code=str(json.loads(content).get('error',{}).get('code',''))
            except (ValueError,AttributeError):
                code=''
            failure='AI_NETWORK_ERROR'
            if response.status_code==429:
                self.response_diagnostics['provider_error_code']=code if code in GLM_429_ERROR_CODES else 'unknown'
                failure={'1302':'AI_RATE_LIMIT','1113':'AI_QUOTA_EXCEEDED','1308':'AI_QUOTA_EXCEEDED'}.get(code,failure)
            elif response.status_code==400:
                failure='AI_CONTENT_BLOCKED' if code=='1301' else 'AI_REQUEST_REJECTED'
            raise ProviderFailure(failure)
        if self.api_key.encode() in content:
            raise ProviderFailure('AI_UNSAFE_RESPONSE')
        try:
            value=json.loads(content)
            choice=value['choices'][0]
            reason=choice['finish_reason']
            self.response_diagnostics['finish_reason']=reason if reason in ('stop','length','tool_calls') else 'other'
            if value['model']!=GLM_MODEL or choice['finish_reason']!='stop':
                raise ValueError()
            content=choice['message']['content']
            if not isinstance(content,str) or not content.strip():
                raise ProviderFailure('AI_EMPTY_RESPONSE')
            answer=json.loads(content)
            if self.api_key in json.dumps(answer,ensure_ascii=False):
                raise ProviderFailure('AI_UNSAFE_RESPONSE')
            kind='object' if isinstance(answer,dict) else 'array' if isinstance(answer,list) else 'null' if answer is None else 'scalar'
            self.response_diagnostics['answer_kind']=kind
            state='not_applicable'
            if isinstance(answer,dict):
                text=answer.get('text')
                state=('missing' if 'text' not in answer else 'null' if text is None else
                    'not_string' if not isinstance(text,str) else 'blank' if not text.strip() else 'nonblank')
            self.response_diagnostics['text_state']=state
            usage=value.get('usage')
            counters=('prompt_tokens','completion_tokens','total_tokens')
            if isinstance(usage,dict) and all(type(usage.get(k)) is int and usage[k]>=0 for k in counters):
                self.usage={k:usage[k] for k in counters}
            return answer
        except (ValueError,KeyError,IndexError,TypeError):
            raise ProviderFailure('AI_INVALID_RESPONSE') from None
