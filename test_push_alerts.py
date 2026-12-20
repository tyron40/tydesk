import os, tempfile, unittest
from unittest.mock import patch

os.environ.setdefault('TYDESK_DATA', tempfile.mkdtemp(prefix='zdesk-push-tests-'))
os.environ.setdefault('TYDESK_PASSWORD','test-password-long-enough')
import server

class PushTests(unittest.TestCase):
    def setUp(self):
        self.c=server.app.test_client()
        self.admin={'Authorization':'Bearer '+server.ADMIN}
        self.config=patch.object(server.push_alerts,'configured',True)
        self.config.start()
        self.addCleanup(self.config.stop)
        server.failed_auth.clear()
        server.devices.clear()
        server.pairings.clear()
        server.enrollment_gate=server.connection_access.EnrollmentGate()
        server.db.execute('DELETE FROM devices')
        server.db.execute('DELETE FROM push_registrations')
        server.db.commit()
        server.push_registrations.expires=0
    def enroll(self):
        code=self.c.post('/api/pairing',headers=self.admin).json['code']
        d=self.c.post('/api/enroll',json={'code':code,'name':'Test Android'}).json
        return d['id'],{'Authorization':'Bearer '+d['token']}
    def test_opt_in_and_offline_delivery(self):
        ident, headers=self.enroll()
        path='/api/devices/'+ident+'/push-registration'
        self.assertEqual(self.c.put(path,json={'token':'a'*100}).status_code,401)
        self.assertEqual(self.c.put(path,headers=headers,json={'token':'bad'}).status_code,400)
        self.assertEqual(self.c.put(path,headers=headers,json={'token':'a'*100}).status_code,204)
        row=self.c.get('/api/devices',headers=self.admin).json[0]
        self.assertFalse(row['online'])
        self.assertTrue(row['push_ready'])
        self.assertNotIn('registration_token',row)
        with patch.object(server.push_alerts,'send',return_value=({ident:'accepted'},[])) as send:
            r=self.c.post('/api/alerts',headers=self.admin,json={'targets':[ident],'title':'Test','message':'Hello'})
            self.assertEqual(r.json['accepted'],1)
            send.assert_called_once_with([(ident,'a'*100)],'Test','Hello')
        self.assertEqual(self.c.delete(path,headers=headers).status_code,204)
        self.assertFalse(self.c.get('/api/devices',headers=self.admin).json[0]['push_ready'])
    def test_revoke_and_invalid_token_cleanup(self):
        ident,headers=self.enroll()
        path='/api/devices/'+ident+'/push-registration'
        self.c.put(path,headers=headers,json={'token':'b'*100})
        with patch.object(server.push_alerts,'send',return_value=({ident:'failed'},[(ident,'b'*100)])):
            r=self.c.post('/api/alerts',headers=self.admin,json={'targets':[ident],'title':'Test','message':'Hello'})
            self.assertEqual(r.json['failed'],1)
        self.assertFalse(self.c.get('/api/devices',headers=self.admin).json[0]['push_ready'])
        self.c.put(path,headers=headers,json={'token':'c'*100})
        self.assertEqual(self.c.delete('/api/devices/'+ident,headers=self.admin).status_code,204)
        self.assertNotIn(ident,server.push_registrations.list(fresh=True))
    def test_admin_only(self):
        ident,headers=self.enroll()
        self.assertEqual(self.c.post('/api/alerts',headers=headers,json={'targets':[ident],'title':'Test','message':'Hi'}).status_code,401)
        self.assertEqual(self.c.post('/api/alerts',headers=self.admin,json={'targets':[ident],'title':'','message':'Hi'}).status_code,400)

if __name__=='__main__': unittest.main()
