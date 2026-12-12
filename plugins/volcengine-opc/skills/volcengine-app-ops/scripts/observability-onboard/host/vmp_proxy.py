"""Loopback-only VMP write bridge; ECS short-lived credentials stay in memory.

HMAC-SHA256 canonicalization follows the official volcengine 1.0.231 SignerV4.
"""
import datetime
import hashlib
import hmac
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.error
import urllib.request

HOST = '__WRITE_HOST__'
PATH = '/workspaces/__WORKSPACE__/api/v1/write'
ROLE = '__ROLE__'


def signed_headers(body, credential, timestamp=None):
    stamp = timestamp or datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    headers = {'Content-Type':'application/x-protobuf','Host':HOST,'X-Date':stamp,
               'X-Security-Token':credential['SessionToken'],
               'X-Content-Sha256':hashlib.sha256(body).hexdigest()}
    canonical_headers = {k.lower():v for k,v in headers.items()}
    keys = sorted(canonical_headers)
    signed = ';'.join(keys)
    canonical = '\n'.join(['POST',PATH,'',''.join(k+':'+canonical_headers[k]+'\n' for k in keys),
                           signed,headers['X-Content-Sha256']])
    scope = stamp[:8]+'/cn-beijing/volcengine-vmp/request'
    string = '\n'.join(['HMAC-SHA256',stamp,scope,hashlib.sha256(canonical.encode()).hexdigest()])
    key = credential['SecretAccessKey'].encode()
    for value in [stamp[:8],'cn-beijing','vmp','request']:
        key = hmac.new(key,value.encode(),hashlib.sha256).digest()
    signature = hmac.new(key,string.encode(),hashlib.sha256).hexdigest()
    headers['Authorization'] = 'HMAC-SHA256 Credential='+credential['AccessKeyId']+'/'+scope+', SignedHeaders='+signed+', Signature='+signature
    headers.update({'Content-Encoding':'snappy','X-Prometheus-Remote-Write-Version':'0.1.0'})
    return headers


def forward(body):
    with urllib.request.urlopen('http://100.96.0.96/volcstack/latest/iam/security_credentials/'+ROLE,timeout=3) as response:
        credential = json.load(response)
    headers = signed_headers(body,credential)
    request = urllib.request.Request('http://'+HOST+PATH,data=body,headers=headers,method='POST')
    try:
        with urllib.request.urlopen(request,timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass
    def do_GET(self):
        self.send_response(200 if self.path=='/healthz' else 404)
        self.end_headers()
    def do_POST(self):
        if self.path!='/api/v1/write' or self.client_address[0]!='127.0.0.1':
            self.send_error(404)
            return
        try:
            length = int(self.headers.get('Content-Length','0'))
            if not 0<length<=8*1024*1024:
                self.send_error(413)
                return
            self.connection.settimeout(15)
            code = forward(self.rfile.read(length))
        except Exception:
            code = 503
        self.send_response(code)
        self.end_headers()


if __name__=='__main__':
    ThreadingHTTPServer(('127.0.0.1',8092),Handler).serve_forever()
