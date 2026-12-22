Foreign key constraints in SQLite are disabled by default and must be turned on per database connection using PRAGMA foreign_keys = ON;

DB_PATH = Path(__file__).parent / "customer.db" ensures tools.py finds customer.db even if you run pytest or eval_runner.py from a different working directory.

Path(__file__).parent is directly used whenever your script needs to find files relative to its own location, rather than depending on whatever folder your terminal happens to be in when you run it.
If you just write open("data.csv"), Python looks inside your current working directory (where you typed python ...). If someone runs your script from a different folder, open("data.csv") breaks with a FileNotFoundError. Using Path(__file__).parent anchors the path to the code itself so it works from anywhere.


uri = f"file:{DB_PATH.as_posix()}?mode=ro"

A URI (Uniform Resource Identifier) is a standard string of characters used to identify a specific resource—such as a web page, local file, email address, or database—either by its location, its name, or both.
• {DB_PATH.as_posix()} — Converts a pathlib.Path object (DB_PATH) to forward slashes (/) so the path works cleanly in a URI across operating systems like Windows.
• ?mode=ro — A query parameter that opens the database in read-only mode.

A URI (Uniform Resource Identifier) identifies a resource by name, location, or both, while a URL (Uniform Resource Locator) is a specific type of URI that tells you where the resource is and how to access it.
• URI (Your Name or Address): "Jane Doe" or "123 Main Street, Apt 4B" both identify who you are.
• URL (Your Full Street Address): "123 Main Street, Apt 4B" specifically tells someone where to find you and how to get there.



DB_PATH.as_posix() converts the pathlib.Path object into a string using forward slashes (/), regardless of the operating system your script is running on.
• Cross-platform URI building. On Windows, str(DB_PATH) outputs backslashes (C:\app\data.db), which break URLs and connection URIs. .as_posix() forces forward slashes (C:/app/data.db) so strings like f"file:{DB_PATH.as_posix()}?mode=ro" work reliably on Windows, macOS, and Linux.


Expression	Output on Windows	Output on Linux / macOS
str(DB_PATH)	'C:\\project\\app.db'	'/project/app.db'
DB_PATH.as_posix()	'C:/project/app.db'	'/project/app.db'


In SQLite, PRAGMA is a special command used to configure the database engine's runtime behavior, inspect internal metadata, and perform maintenance.
Enabling core features. By default, SQLite leaves certain standard database behaviors turned off for backwards compatibility. For example, foreign key constraints are not enforced unless you explicitly run PRAGMA foreign_keys = ON; for your connection.

Inspecting database schemas and metadata. SQLite does not have standard DESCRIBE or SHOW TABLES commands. Instead, you use metadata pragmas like PRAGMA table_info('users'); or PRAGMA index_list('orders'); to programmatically inspect column names, data types, and indexes.