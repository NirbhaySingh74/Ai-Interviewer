import io
import unittest
from unittest.mock import patch

from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject
import app
from fastapi.testclient import TestClient


def sample():
    writer = PdfWriter()
    page = writer.add_blank_page(600, 800)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")][NameObject("/Font")] = DictionaryObject({NameObject("/F"): font})
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F 10 Tf 10 700 Td (Built Python APIs and a document retrieval chatbot using vector search.) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    file = io.BytesIO()
    writer.write(file)
    file.seek(0)
    return file


def prepare(client):
    return client.post("/api/prepare", data=dict(name="Alex", role="AI engineer"), files={"resume": ("cv.pdf", sample())})


plan = dict(questions=["Explain retrieval"]*app.COUNT, focus="Retrieval")
grade = dict(knowledge=80, evidence=70, clarity=90, feedback="Good", practice="Add metrics")


class Interview(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app.app, follow_redirects=False)
        self.client.post("/guest")

    def send(self, action, **kw):
        return self.client.post("/api/interview", json=dict(action=action, **kw))

    def test_invalid(self):
        self.assertEqual(self.send("text").status_code, 400)
        r = self.client.post("/api/prepare", data=dict(name="A", role="B"), files={"resume": ("a.pdf", b"bad")})
        self.assertEqual(r.status_code, 400)

    @patch("app.generate", side_effect=[plan, grade])
    def test_text(self, llm):
        self.assertEqual(prepare(self.client).status_code, 200)
        self.assertIn("Python APIs", llm.call_args.args[1]["resume"])
        self.assertEqual(self.send("text").json()["index"], 0)
        self.assertEqual(self.send("answer", index=0, answer=" ").status_code, 400)
        for i in range(app.COUNT):
            r = self.send("answer", index=i, answer="Used cosine similarity")
        self.assertEqual(r.json()["total"], 80)

    @patch.dict("os.environ", BEYOND_PRESENCE_AVATAR_ID="test")
    @patch("app.generate", side_effect=[plan, grade])
    @patch("app.api", side_effect=[dict(id="agent"), dict(id="room", livekit_url="url", livekit_token="token"),
                                   [], [dict(sender="user", message="Example")], None])
    def test_video(self, api, llm):
        prepare(self.client)
        self.assertEqual(self.send("video").json()["token"], "token")
        self.assertEqual(self.send("finish").status_code, 400)
        self.assertEqual(self.send("finish").json()["total"], 80)


class Accounts(unittest.TestCase):
    def test_login(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as root, patch.object(app.app.state, 'accounts', root+'/users.db'):
            client = TestClient(app.app, follow_redirects=False)
            user = dict(email='Test@example.org', password='test123')
            signup = dict(user, confirm_password=user['password'])
            self.assertNotIn('name="confirm_password"', client.get('/login').text)
            self.assertIn('aria-controls="confirm_password"', client.get('/register').text)
            for invalid in (user, dict(user, confirm_password='test124')):
                result = client.post('/register', data=invalid)
                self.assertEqual(result.status_code, 400)
                self.assertIn('Passwords do not match.', result.text)
            for path in ('/register', '/login'):
                self.assertIn('minlength="7"', client.get(path).text)
                short = client.post(path, data=dict(user, password='test12'))
                self.assertEqual(short.status_code, 400)
                self.assertIn('between 7 and 256', short.text)
            self.assertEqual(client.get('/interview').headers['location'], '/')
            self.assertEqual(client.post('/api/prepare').status_code, 401)
            self.assertEqual(client.post('/register', data=signup).headers['location'], '/interview')
            self.assertNotIn(user['password'].encode(), Path(root+'/users.db').read_bytes())
            self.assertIn(b'test@example.org', client.get('/interview').content)
            client.post('/logout')
            self.assertEqual(client.post('/api/interview').status_code, 401)
            self.assertEqual(client.post('/register', data=signup).status_code, 400)
            self.assertEqual(client.post('/login', data=dict(user, password='wrong-password')).status_code, 400)
            self.assertEqual(client.post('/login', data=user).headers['location'], '/interview')
            self.assertEqual(client.post('/logout', headers={'Origin':'https://other.example'}).status_code, 403)

    @patch('app.generate', return_value=plan)
    def test_guest(self, llm):
        guest = TestClient(app.app, follow_redirects=False)
        self.assertIn(b'Continue as guest', guest.get('/').content)
        self.assertIn(b'Try a sample', guest.post('/guest', follow_redirects=True).content)
        self.assertEqual(guest.post('/api/sample').json()['count'], app.COUNT)
        other = TestClient(app.app, follow_redirects=False)
        other.post('/guest')
        self.assertEqual(other.post('/api/interview', json={'action':'text'}).status_code, 400)
        self.assertEqual(guest.post('/api/interview', json={'action':'text'}).status_code, 200)
        guest.post('/logout')
        self.assertEqual(guest.get('/interview').headers['location'], '/')


class VideoErrors(unittest.TestCase):
    @patch.dict('os.environ', BEYOND_PRESENCE_API_KEY='fake')
    @patch('app.httpx.request')
    def test_payment_required(self, request):
        for detail, expected in [
            ('You have reached your usage limit.', 'reports a usage limit'),
            ('This feature is not available on your current plan.', 'unavailable on the current plan'),
            ('unrecognized private error', 'Check plan access')
        ]:
            request.return_value = app.httpx.Response(
                402, request=app.httpx.Request('POST', 'https://api.bey.dev/v1/livekit-rooms'),
                json={'detail': detail})
            with self.assertRaises(app.Problem) as error:
                app.api('Beyond Presence', 'livekit-rooms', {})
            message = str(error.exception)
            self.assertIn('opening the video room (402)', message)
            self.assertIn(expected, message)
            self.assertIn('Text interview', message)
            self.assertNotIn('private error', message)

    @patch.dict('os.environ', BEYOND_PRESENCE_API_KEY='fake', BEYOND_PRESENCE_AVATAR_ID='avatar')
    @patch('app.generate', side_effect=[plan, grade])
    @patch('app.httpx.request')
    def test_hosted_video(self, request, llm):
        def response(data, status=200):
            return app.httpx.Response(status, json=data, request=app.httpx.Request('POST','https://api.bey.dev'))
        link='https://bey.chat/11111111-1111-1111-1111-111111111111'
        request.side_effect=[
            response({'id':'mine'}),
            response({'detail':'Programmatic LiveKit room creation is only available from the Growth Plan onwards. Conversations can be started at '+link+' on any plan.'},402),
            response({'data':[{'id':'other','agent_id':'other','status':{'type':'completed'}}]}),
            response({'data':[{'id':'correct','agent_id':'mine','status':{'type':'completed'}}]}),
            response([{'sender':'user','message':'Answer'}]),response({})]
        client=TestClient(app.app, follow_redirects=False)
        client.post('/guest')
        prepare(client)
        def send(action):
            return client.post('/api/interview',json={'action':action})
        self.assertEqual(send('video').json(),{'hosted':link})
        self.assertEqual(send('finish').status_code,400)
        self.assertEqual(send('finish').json()['total'],80)
        self.assertTrue(request.call_args_list[-2].args[1].endswith('/correct/messages'))


class FastAPIRoutes(unittest.TestCase):
    def test_validation(self):
        with TestClient(app.app) as client:
            client.post('/guest')
            invalid = client.post('/api/interview', json={'action': 'answer', 'index': '1'})
            self.assertEqual(invalid.status_code, 422)
            self.assertIn('error', invalid.json())
            large = client.post('/api/prepare', files={'resume': ('large.pdf', b'x' * ((app.MB+1)*1048576))})
            self.assertEqual(large.status_code, 413)
            self.assertIn('error', large.json())

    def test_pages(self):
        with TestClient(app.app) as client:
            for path in ('/', '/login', '/register', '/static/app.js', '/docs'):
                self.assertEqual(client.get(path).status_code, 200)
            paths = client.get('/openapi.json').json()['paths']
            self.assertIn('multipart/form-data', paths['/api/prepare']['post']['requestBody']['content'])


class PasswordRecovery(unittest.TestCase):
    def setUp(self):
        import tempfile
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(patch.object(app.app.state, 'accounts', directory.name+'/users.db'))
        self.enterContext(patch.dict('os.environ', SMTP_HOST='smtp.example.org', SMTP_FROM='app@example.org',
                                     SMTP_PORT='587', SMTP_USER='', APP_HOST='https://practice.example.org'))
        self.smtp = self.enterContext(patch('recovery.smtplib.SMTP')).return_value.__enter__.return_value
        self.client = TestClient(app.app, follow_redirects=False)
        self.user = dict(email='person@example.org', password='original123')
        self.assertEqual(self.client.post('/register', data=dict(self.user, confirm_password='original123')).status_code, 303)
        self.browser = TestClient(app.app, follow_redirects=False)

    def send(self):
        return self.browser.post('/forgot-password', data={'email':self.user['email']})

    def reset_data(self):
        message = self.smtp.send_message.call_args.args[0]
        self.assertEqual(message['To'], self.user['email'])
        link = message.get_content().splitlines()[2]
        self.assertTrue(link.startswith('https://practice.example.org/reset-password#'))
        return dict(token=link.split('#')[1], password='changed123', confirm_password='changed123')

    def test_recovery(self):
        self.assertIn('Forgot password?', self.browser.get('/login').text)
        self.assertNotIn('Forgot password?', self.browser.get('/register').text)
        self.assertIn('confirm_password', self.browser.get('/reset-password').text)
        response = self.send()
        unknown = self.browser.post('/forgot-password', data={'email':'unknown@example.org'})
        self.assertEqual(response.text, unknown.text)
        self.send()
        self.smtp.send_message.assert_called_once()
        data = self.reset_data()
        for field in ('token', 'confirm_password'):
            self.assertEqual(self.browser.post('/reset-password', data=dict(data, **{field:'wrong'})).status_code, 400)
        self.assertEqual(self.browser.post('/reset-password', data=data).status_code, 200)
        self.assertEqual(self.browser.post('/reset-password', data=data).status_code, 400)
        self.assertEqual(self.client.get('/interview').status_code, 303)
        self.assertEqual(self.browser.post('/login', data=self.user).status_code, 400)
        self.assertEqual(self.browser.post('/login', data=dict(self.user,password='changed123')).status_code, 303)

    def test_expired(self):
        self.send()
        with patch('recovery.time.time', return_value=9999999999):
            self.assertEqual(self.browser.post('/reset-password', data=self.reset_data()).status_code, 400)

    def test_mail_unavailable(self):
        with patch.dict('os.environ', SMTP_HOST=''):
            self.assertEqual(self.send().status_code, 503)
        self.smtp.send_message.side_effect=OSError('failed')
        with self.assertLogs('recovery', level='ERROR'):
            self.send()
        self.assertEqual(self.browser.post('/reset-password', data=self.reset_data()).status_code, 400)
