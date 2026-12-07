#!/usr/bin/env python3
"""Executa comando no PC e, opcionalmente, baixa print JPG na mesma conexão."""
import os
import sys
import time

sys.path.insert(0, os.path.expanduser('~/workspace/pc-access'))
from ssh_pc import connect


def run(client, command):
    _, stdout, stderr = client.exec_command(command, timeout=120)
    out = stdout.read().decode('utf-8', 'replace')
    err = stderr.read().decode('utf-8', 'replace')
    if out:
        print(out, end='')
    if err:
        print('STDERR:', err, file=sys.stderr)


def main():
    args = sys.argv[1:]
    want_print = '--print' in args
    args = [arg for arg in args if arg != '--print']
    command = args[0] if args else 'whoami'
    started = time.time()
    client = connect()
    try:
        run(client, command)
        if want_print:
            run(client, 'schtasks /run /tn MusePrintRapido')
            time.sleep(1.5)
            local = os.path.expanduser('~/workspace/your_files/print-pc.jpg')
            os.makedirs(os.path.dirname(local), exist_ok=True)
            sftp = client.open_sftp()
            sftp.get(r'C:\Users\SEU_USUARIO\Pictures\muse-print.jpg', local)
            sftp.close()
            print(local, os.path.getsize(local))
    finally:
        client.close()
    print(f'tempo={time.time() - started:.1f}s')


if __name__ == '__main__':
    main()
