"""POST/fetch SSE for local conversation clients; native clients use the same events."""
import json


def stream_response(handler,bridge,request):
    handler.send_response(200)
    handler.send_header('Content-Type','text/event-stream; charset=utf-8')
    handler.send_header('Cache-Control','no-store')
    handler.send_header('X-Accel-Buffering','no')
    handler.send_header('Connection','close')
    handler.end_headers();handler.close_connection=True
    terminal=False
    def emit(event):
        nonlocal terminal
        data=json.dumps(event,ensure_ascii=False,separators=(',',':'))
        handler.wfile.write(('event: '+event.get('event','message')+'\ndata: '+data+'\n\n').encode())
        handler.wfile.flush()
        terminal = terminal or event.get('event') in ('done','error','cancelled')
    try:
        result=bridge.discuss_result({**request,'_emit':emit})
        if not terminal:
            emit({'type':'answer','action':'ask','requestId':request.get('requestId'),**result})
    except (BrokenPipeError,ConnectionResetError):pass
    except (ValueError,KeyError):
        try:emit({'type':'answer','action':'ask','requestId':request.get('requestId'),
                  'error':'Motchi could not start this answer. Check the active conversation and try again.'})
        except (BrokenPipeError,ConnectionResetError):pass
