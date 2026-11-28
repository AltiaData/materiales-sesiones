import unittest,sys,json,time,uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
import httpx,jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config import Settings,CLI_CLIENT_ID
from auth import TokenVerifier,AuthError
from gateway import GatewayClient,sanitized
from app import create_app,Admission

TENANT='6d20de0d-7ad9-4987-a70d-4f3e06b8194a'
CLIENT='25eb0767-4539-4d2d-94bb-6ddf4b7ce071'
USER='d739fce8-b841-4f06-a7a7-d0cf980eab14'
SETTINGS=Settings(TENANT,CLIENT,frozenset([USER]),'https://adb-7405608238709314.14.azuredatabricks.net',str(uuid.uuid4()),'https://portal.example','unit-secret-only-123456789')
KEY=rsa.generate_private_key(public_exponent=65537,key_size=2048)
JWK={**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key())),'kid':'test-key','use':'sig'}

def token(**changes):
    now=int(time.time())
    claims={'iss':SETTINGS.issuer,'aud':CLIENT,'tid':TENANT,'oid':USER,'scp':'access_as_user','azp':CLIENT,'ver':'2.0','iat':now,'nbf':now,'exp':now+600,'name':'Test Operator'}
    claims.update(changes)
    return jwt.encode(claims,KEY,algorithm='RS256',headers={'kid':'test-key'})

class StartupTests(unittest.TestCase):
    def test_real_lifespan_initializes_async_sdk_without_network(self):
        with TestClient(create_app(SETTINGS)) as client:
            self.assertEqual(client.get('/healthz').status_code,200)
            self.assertIsInstance(client.app.state.gateway,GatewayClient)
            self.assertEqual(client.post('/api/invoke/revenue',json={}).status_code,401)

class AuthTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.requests=[]
        def serve(req):
            self.requests.append(req)
            return httpx.Response(200,json={'keys':[JWK]})
        self.http=httpx.AsyncClient(transport=httpx.MockTransport(serve))
        self.verifier=TokenVerifier(SETTINGS,self.http)
    async def asyncTearDown(self):await self.http.aclose()
    async def test_valid_delegated_token_and_cache(self):
        for _ in range(2):self.assertEqual((await self.verifier.verify('Bearer '+token()))['oid'],USER)
        self.assertEqual(len(self.requests),1)
    async def test_preauthorized_cli_client(self):
        self.assertEqual((await self.verifier.verify('Bearer '+token(azp=CLI_CLIENT_ID)))['oid'],USER)
    async def test_rejects_wrong_tenant_audience_issuer_expired_version(self):
        for change in [{'tid':str(uuid.uuid4())},{'aud':'https://management.azure.com/'},{'iss':'https://evil.example'}, {'exp':int(time.time())-100},{'ver':'1.0'}]:
            with self.subTest(change=change),self.assertRaises(AuthError) as caught:
                await self.verifier.verify('Bearer '+token(**change))
            self.assertEqual(caught.exception.status,401)
    async def test_denies_user_client_scope(self):
        for change in [{'oid':str(uuid.uuid4())},{'azp':str(uuid.uuid4())},{'scp':'other_scope'}]:
            with self.subTest(change=change),self.assertRaises(AuthError) as caught:
                await self.verifier.verify('Bearer '+token(**change))
            self.assertEqual(caught.exception.status,403)
    async def test_missing_malformed_and_hmac_tokens(self):
        bad=jwt.encode({'oid':USER},'x'*64,algorithm='HS256',headers={'kid':'test-key'})
        for value in [None,'Basic abc','Bearer malformed','Bearer '+bad,'Bearer '+'a'*16385]:
            with self.subTest(value=str(value)[:20]),self.assertRaises(AuthError):await self.verifier.verify(value)
    async def test_invalid_signature(self):
        other=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        forged=jwt.encode(jwt.decode(token(),options={'verify_signature':False}),other,algorithm='RS256',headers={'kid':'test-key'})
        with self.assertRaises(AuthError):await self.verifier.verify('Bearer '+forged)
    async def test_unknown_kid_does_not_spam_jwks(self):
        bad=jwt.encode({},KEY,algorithm='RS256',headers={'kid':'unknown'})
        for _ in range(3):
            with self.assertRaises(AuthError):await self.verifier.verify('Bearer '+bad)
        self.assertEqual(len(self.requests),1)

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.verifier=SimpleNamespace(verify=AsyncMock(return_value={'oid':USER,'name':'Test'}))
        self.gateway=SimpleNamespace(invoke=AsyncMock(return_value={'status':200,'body':{'agent':'revenue','report':{}},'request_id':'safe'}))
        self.app=create_app(SETTINGS,verifier=self.verifier,gateway=self.gateway)
        self.client=TestClient(self.app)
    def tearDown(self):self.client.close()
    def test_public_config_has_no_secret(self):
        response=self.client.get('/api/config')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['scope'],SETTINGS.scope)
        self.assertNotIn('allowed_object_ids',response.text)
        self.assertIn("script-src 'self'",response.headers['content-security-policy'])
        self.assertEqual(response.headers['cache-control'],'no-store')
    def test_missing_auth_never_calls_foundry(self):
        self.verifier.verify.side_effect=AuthError(401,'AUTHENTICATION_REQUIRED')
        self.assertEqual(self.client.post('/api/invoke/revenue',json={}).status_code,401)
        self.gateway.invoke.assert_not_called()
    def test_access_denied_never_calls_foundry(self):
        self.verifier.verify.side_effect=AuthError(403,'USER_NOT_ALLOWED')
        self.assertEqual(self.client.post('/api/invoke/atencion',json={}).status_code,403)
        self.gateway.invoke.assert_not_called()
    def test_fixed_revenue_payload_only(self):
        self.assertEqual(self.client.post('/api/invoke/revenue',json={}).status_code,200)
        for payload in [{'sql':'SELECT 1'},{'endpoint':'https://evil.example'},{'session_id':'other'}]:
            self.assertEqual(self.client.post('/api/invoke/revenue',json=payload).status_code,400)
        self.assertEqual(self.gateway.invoke.await_count,1)
    def test_attention_contract(self):
        good={'booking_id':'900020001','request':' Cambiar fechas '}
        self.assertEqual(self.client.post('/api/invoke/atencion',json=good).status_code,200)
        self.assertEqual(self.gateway.invoke.call_args.args[1]['request'],'Cambiar fechas')
        for payload in [{},dict(good,booking_id=1),dict(good,request=''),dict(good,request='x'*4001),dict(good,service='evil')]:
            self.assertEqual(self.client.post('/api/invoke/atencion',json=payload).status_code,400)
    def test_oversize_malformed_and_media_type(self):
        for kwargs,expected in [({'content':'x'*16385,'headers':{'content-type':'application/json'}},413),({'content':'[','headers':{'content-type':'application/json'}},400),({'content':'{}'},415)]:
            self.assertEqual(self.client.post('/api/invoke/revenue',**kwargs).status_code,expected)
        self.gateway.invoke.assert_not_called()
    def test_cross_origin_rejected(self):
        self.assertEqual(self.client.post('/api/invoke/revenue',json={},headers={'origin':'https://evil.example'}).status_code,403)
        self.gateway.invoke.assert_not_called()
    def test_unknown_agent(self):
        self.assertEqual(self.client.post('/api/invoke/arbitrary',json={}).status_code,404)
    def test_expected_agent_failure_preserved(self):
        self.gateway.invoke.return_value={'status':502,'body':{'error':'MCP_TOOL_ERROR'}}
        response=self.client.post('/api/invoke/atencion',json={'booking_id':'999999999','request':'Cambiar'})
        self.assertEqual(response.status_code,502)
        self.assertEqual(response.json()['body']['error'],'MCP_TOOL_ERROR')
    def test_internal_error_does_not_leak_secrets(self):
        self.gateway.invoke.side_effect=RuntimeError('client_secret=do-not-return')
        response=self.client.post('/api/invoke/revenue',json={})
        self.assertEqual(response.status_code,500)
        self.assertNotIn('do-not-return',response.text)
        self.assertFalse(self.app.state.admission.active)
    def test_per_user_rate_limit(self):
        for _ in range(6):self.assertEqual(self.client.post('/api/invoke/revenue',json={}).status_code,200)
        response=self.client.post('/api/invoke/revenue',json={})
        self.assertEqual(response.status_code,429)
        self.assertEqual(self.gateway.invoke.await_count,6)
    def test_concurrent_user_request_blocked(self):
        self.app.state.admission.enter(USER)
        self.assertEqual(self.client.post('/api/invoke/revenue',json={}).status_code,409)
        self.gateway.invoke.assert_not_called()

if __name__=='__main__':unittest.main()
