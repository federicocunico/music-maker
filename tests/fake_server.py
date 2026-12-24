"""The server with its two doors and stand-ins for the models.

    python tests/fake_server.py WORKSPACE PORT REMOTE_PORT

Its admin's password is ``PASSWORD``, which is no secret: the server is only for tests.
"""

import sys
from pathlib import Path

from fake_studio import WORKER, songs_to_add

PASSWORD = "only for the tests"


def main() -> None:
    from fakes import CARD
    from music_maker.studio import computer
    from music_maker.studio.accounts import Accounts
    from music_maker.studio.serve import StudioError, serve_everyone
    from music_maker.studio.server import FOLDER

    computer.card = lambda: CARD
    workspace = Path(sys.argv[1])
    songs_to_add(workspace)
    accounts = Accounts(workspace / FOLDER)
    if not accounts.admin_is_set():
        accounts.set_admin_password(PASSWORD)
    try:
        serve_everyone(workspace, int(sys.argv[2]), int(sys.argv[3]), False, print, worker=WORKER)
    except StudioError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
