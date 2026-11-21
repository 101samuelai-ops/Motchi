import http.client
import json
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import sys,tempfile,threading,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/completion-pet/scripts'))
from chat_controller import ChatController
from chat_http import stream_response

class HTTPChatTests(unittest.TestCase):
    def test_sse_delta_arrives_before_generation_finishes_and_stop_retains_partial(self):
        with tempfile.TemporaryDirectory() as d:
            gate=threading.Event();self.addCleanup(gate.set)
            class Bridge:
                def discuss_result(self,request):return self.chat.run(request,self.route)
                def route(self,request):
                    self.chat.delta('Visible now');gate.wait(3);request['_permitted']();return {'text':'Late answer'}
            bridge=Bridge();bridge.chat=ChatController(bridge,Path(d)/'chat.db')
            class Handler(BaseHTTPRequestHandler):
                def log_message(self,*_):pass
                def do_POST(self):
                    value=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                    stream_response(self,bridge,value)
            server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
            threading.Thread(target=server.serve_forever,daemon=True).start();self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
            conn=http.client.HTTPConnection(*server.server_address,timeout=4);self.addCleanup(conn.close)
            conn.request('POST','/chat/stream',json.dumps({'text':'Explain','conversationScope':'open'}),{'Content-Type':'application/json'})
            response=conn.getresponse();self.assertIn('text/event-stream',response.getheader('Content-Type'))
            events=[]
            while not events or events[-1]['event']!='delta':
                line=response.readline().decode()
                if line.startswith('data: '):events.append(json.loads(line[6:]))
            self.assertEqual(events[-1]['text'],'Visible now');self.assertFalse(gate.is_set())
            bridge.chat.stop({'thread':'general','generationId':events[-1]['generationId']});gate.set()
            tail=response.read().decode();self.assertIn('event: cancelled',tail)
            self.assertEqual(bridge.chat.store.view('general')['turns'][-1]['answer'],'Visible now')
