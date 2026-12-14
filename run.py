"""Start the hospital management web app on this computer.

    python run.py              # http://127.0.0.1:5000
    python run.py --demo       # also load demo doctors, patients and bills
"""

import argparse

from hms import create_app
from hms.seed import seed_demo


def main():
    parser = argparse.ArgumentParser(description="Run the hospital management web app.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--db", help="Path to the SQLite database file")
    parser.add_argument("--demo", action="store_true", help="Load demo data if the database is empty")
    args = parser.parse_args()

    config = {"DATABASE": args.db} if args.db else {}
    app = create_app(config)

    if args.demo:
        with app.app_context():
            if seed_demo():
                print("Demo data loaded.")
            else:
                print("Database already has patients; demo data skipped.")

    app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
