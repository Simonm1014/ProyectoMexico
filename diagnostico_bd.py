import os
from dotenv import load_dotenv
import psycopg2
load_dotenv()
url = os.environ["DATABASE_URL"].replace("postgresql+psycopg2://", "postgresql://")
try:
    psycopg2.connect(url).close()
    print("CONEXION OK")
except UnicodeDecodeError as e:
    print("Mensaje real del servidor:")
    print(e.object.decode("cp1252", errors="replace"))
except Exception as e:
    print(type(e).__name__, e)
