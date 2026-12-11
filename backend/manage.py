"""Local operator commands. Passwords are entered interactively."""
import argparse
import getpass
import re
from . import store

def main():
    cli=argparse.ArgumentParser()
    commands=cli.add_subparsers(dest="cmd",required=True)
    commands.add_parser("init")
    user=commands.add_parser("user")
    user.add_argument("--username",required=True)
    user.add_argument("--role",required=True,choices=["student","admin","verifier"])
    user.add_argument("--institution",default="northbridge")
    args=cli.parse_args()
    store.init()
    if args.cmd=="user":
        if not re.fullmatch(r"[a-zA-Z0-9_.-]{3,48}",args.username) or args.username.startswith("demo-"):
            cli.error("Choose a 3–48 character username outside the demo namespace.")
        password=getpass.getpass("Password (12 or more characters): ")
        if not 12 <= len(password) <= 128 or getpass.getpass("Confirm password: ")!=password:
            cli.error("Invalid length or confirmation.")
        with store.database(True) as con:
            if not con.execute("SELECT id FROM institutions WHERE id=?",(args.institution,)).fetchone():
                cli.error("Unknown institution.")
            con.execute("INSERT INTO users VALUES(?,?,?,?,0)",(args.username,args.role,args.institution,store.password_hash(password)))
        print("Account created.")
    else:
        print("Initialized",store.folder())

if __name__=="__main__":
    main()
