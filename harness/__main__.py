import argparse
import json
from .core import Store
from .server import make_server

def main():
    parser=argparse.ArgumentParser(description='Read-only source catalog and managed local workflow')
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('scan');sub.add_parser('stats');sub.add_parser('knowledge-sync');serve=sub.add_parser('serve');serve.add_argument('--port',type=int,default=8770)
    args=parser.parse_args();store=Store()
    if args.command=='serve':
        server=make_server(store,args.port,auto_knowledge=True)
        print(f'Data Harness: http://127.0.0.1:{server.server_port} (external sources read-only)',flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
        finally:
            server.knowledge_sync.stop()
            server.server_close()
    else:
        if args.command=='knowledge-sync':
            from .knowledge import build
            out=build(store)
        else: out=store.scan() if args.command=='scan' else store.stats()
        print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
