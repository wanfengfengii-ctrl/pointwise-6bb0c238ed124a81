import argparse
from pathlib import Path

from app.editions.workbench import serve_workbench
from app.logbook.handlers import serve_logbook
from app.reader.handlers import serve_reader
from app.studio.handlers import serve_studio


def main():
    parser = argparse.ArgumentParser(description='Run a local radio cue desk')
    commands = parser.add_subparsers(dest='role', required=True)
    factories = {'workbench': serve_workbench, 'studio': serve_studio, 'reader': serve_reader}
    for role in (*factories, 'logbook'):
        command = commands.add_parser(role)
        command.add_argument('--db', required=True, type=Path)
        command.add_argument('--port', required=True, type=int)
        if role == 'logbook':
            command.add_argument('--studio-url', required=True)
            command.add_argument('--reader-url', required=True)
    args = parser.parse_args()
    if args.role == 'logbook':
        server = serve_logbook(args.db, args.studio_url, args.reader_url, port=args.port)
    else:
        server = factories[args.role](args.db, port=args.port)
    with server:
        print(f'{args.role} listening on http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
