from pathlib import Path
import re

path = Path("app.py")
source = path.read_text(encoding="utf-8")

replacement = '''
def export_table_csv(table, filename):
    allowed_tables = {"tickets", "assets"}
    if table not in allowed_tables:
        return "Table non autorisée", 400

    con = db()
    try:
        cursor = con.execute(f"SELECT * FROM {table} ORDER BY id")
        headers = [column[0] for column in cursor.description]
        data = cursor.fetchall()
    finally:
        con.close()

    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(headers)

    for row in data:
        writer.writerow([row[column] for column in headers])

    return Response(
        "\\\\ufeff" + output.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@app.route("/export/tickets")
def export_tickets():
    return export_table_csv("tickets", "tickets.csv")


@app.route("/export/assets")
def export_assets():
    return export_table_csv("assets", "inventaire.csv")


'''

pattern = r'@app\.route\("/export/tickets"\).*?(?=@app\.route\("/health"\))'

updated, count = re.subn(
    pattern,
    lambda match: replacement,
    source,
    count=1,
    flags=re.S
)

if count != 1:
    raise SystemExit("ERREUR : bloc des exports introuvable. Aucun changement effectué.")

path.write_text(updated, encoding="utf-8")
print("Correctif des exports applique.")
