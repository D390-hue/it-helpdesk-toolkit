import os
import csv
import io
import sqlite3
import socket
import platform
import logging

from datetime import datetime
from flask import (
    Flask, request, redirect, url_for,
    render_template_string, Response, jsonify, flash
)

try:
    import psutil
except ImportError:
    psutil = None


BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "database", "helpdesk.db")

os.makedirs(os.path.dirname(DB), exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get(
    "HELPDESK_SECRET",
    "local-helpdesk-change-this-key"
)

logging.basicConfig(level=logging.INFO)


def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def init_db():
    con = db()

    try:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS tickets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL DEFAULT 'Sans titre',
            description TEXT DEFAULT '',
            priority TEXT DEFAULT 'Normale',
            status TEXT DEFAULT 'Ouvert',
            requester TEXT DEFAULT 'Utilisateur',
            created_at TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS assets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL DEFAULT 'Equipement',
            asset_type TEXT DEFAULT 'Ordinateur',
            serial_number TEXT DEFAULT '',
            assigned_to TEXT DEFAULT '',
            location TEXT DEFAULT '',
            status TEXT DEFAULT 'En service',
            created_at TEXT DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS activity_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action TEXT NOT NULL DEFAULT 'Activite',
            details TEXT DEFAULT '',
            created_at TEXT DEFAULT ''
        );
        """)

        migrations = {
            "tickets": {
                "title": "TEXT NOT NULL DEFAULT 'Sans titre'",
                "description": "TEXT DEFAULT ''",
                "priority": "TEXT DEFAULT 'Normale'",
                "status": "TEXT DEFAULT 'Ouvert'",
                "requester": "TEXT DEFAULT 'Utilisateur'",
                "created_at": "TEXT DEFAULT ''"
            },
            "assets": {
                "name": "TEXT NOT NULL DEFAULT 'Equipement'",
                "asset_type": "TEXT DEFAULT 'Ordinateur'",
                "serial_number": "TEXT DEFAULT ''",
                "assigned_to": "TEXT DEFAULT ''",
                "location": "TEXT DEFAULT ''",
                "status": "TEXT DEFAULT 'En service'",
                "created_at": "TEXT DEFAULT ''"
            },
            "activity_logs": {
                "action": "TEXT NOT NULL DEFAULT 'Activite'",
                "details": "TEXT DEFAULT ''",
                "created_at": "TEXT DEFAULT ''"
            }
        }

        for table, columns in migrations.items():
            existing = {
                row["name"]
                for row in con.execute(
                    f"PRAGMA table_info({table})"
                ).fetchall()
            }

            for column, definition in columns.items():
                if column not in existing:
                    con.execute(
                        f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
                    )

        con.commit()

    except Exception:
        con.rollback()
        raise

    finally:
        con.close()


def log_action(action, details=""):
    con = db()
    try:
        con.execute(
            "INSERT INTO activity_logs (action, details, created_at) VALUES (?, ?, ?)",
            (action, details, now())
        )
        con.commit()
    finally:
        con.close()


def count_rows(table):
    allowed = {"tickets", "assets", "activity_logs"}
    if table not in allowed:
        return 0

    con = db()
    try:
        return con.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]
    finally:
        con.close()


def page(title, content):
    return render_template_string("""
    <!DOCTYPE html>
    <html lang="fr">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>{{ title }} - IT Helpdesk</title>
        <style>
            :root {
                --bg: #090909;
                --panel: #151515;
                --red: #E32636;
                --lime: #B7F500;
                --text: #f5f5f5;
                --muted: #999;
                --border: #292929;
            }

            * { box-sizing: border-box; }

            body {
                margin: 0;
                background: var(--bg);
                color: var(--text);
                font-family: Arial, sans-serif;
            }

            .sidebar {
                position: fixed;
                top: 0;
                left: 0;
                width: 250px;
                height: 100vh;
                background: #111;
                border-right: 1px solid var(--border);
                padding: 25px 18px;
                overflow-y: auto;
            }

            .logo {
                font-size: 21px;
                font-weight: bold;
                margin-bottom: 35px;
            }

            .logo span { color: var(--red); }

            .nav-title {
                color: var(--muted);
                font-size: 11px;
                text-transform: uppercase;
                margin: 22px 10px 10px;
            }

            .sidebar a {
                display: block;
                color: #ccc;
                text-decoration: none;
                padding: 12px;
                border-radius: 8px;
                margin-bottom: 5px;
                font-size: 14px;
            }

            .sidebar a:hover,
            .sidebar a.active {
                background: #281416;
                color: white;
                border-left: 3px solid var(--red);
            }

            .main {
                margin-left: 250px;
                padding: 35px;
                min-height: 100vh;
            }

            h1 { margin-top: 0; font-size: 27px; }
            h2 { font-size: 19px; }

            .muted { color: var(--muted); }

            .grid {
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
                gap: 18px;
                margin: 25px 0;
            }

            .card {
                background: var(--panel);
                border: 1px solid var(--border);
                border-radius: 12px;
                padding: 22px;
                margin-bottom: 18px;
            }

            .number {
                font-size: 32px;
                font-weight: bold;
                margin-top: 12px;
                color: var(--lime);
            }

            input, textarea, select {
                display: block;
                width: 100%;
                background: #0c0c0c;
                color: white;
                border: 1px solid #383838;
                border-radius: 7px;
                padding: 12px;
                margin: 8px 0 17px;
            }

            textarea { min-height: 110px; resize: vertical; }

            button, .btn {
                display: inline-block;
                background: var(--red);
                color: white;
                border: 0;
                border-radius: 7px;
                padding: 11px 17px;
                cursor: pointer;
                text-decoration: none;
            }

            button:hover, .btn:hover { opacity: .85; }

            table {
                width: 100%;
                border-collapse: collapse;
                background: var(--panel);
                border-radius: 10px;
                overflow: hidden;
            }

            th, td {
                text-align: left;
                padding: 13px;
                border-bottom: 1px solid var(--border);
                font-size: 13px;
            }

            th { color: var(--lime); }

            .tag {
                display: inline-block;
                padding: 5px 9px;
                background: #282828;
                border-radius: 5px;
            }

            .alert {
                background: #281416;
                padding: 12px;
                border-radius: 7px;
                margin-bottom: 15px;
            }

            .mobile-header { display: none; }

            @media(max-width: 800px) {
                .sidebar {
                    position: relative;
                    width: 100%;
                    height: auto;
                    padding: 15px;
                }

                .logo { margin-bottom: 12px; }

                .sidebar a {
                    display: inline-block;
                    padding: 9px;
                }

                .nav-title { display: none; }

                .main {
                    margin-left: 0;
                    padding: 20px;
                }
            }
        </style>
    </head>
    <body>
        <aside class="sidebar">
            <div class="logo">IT <span>HELPDESK</span></div>

            <div class="nav-title">Principal</div>
            <a href="/">Dashboard</a>
            <a href="/tickets">Tickets</a>
            <a href="/assets">Equipements</a>

            <div class="nav-title">Outils</div>
            <a href="/diagnostics">Diagnostics systeme</a>
            <a href="/network-test">Test reseau</a>
            <a href="/search">Recherche</a>

            <div class="nav-title">Rapports</div>
            <a href="/statistics">Statistiques</a>
            <a href="/logs">Journal d'activite</a>
            <a href="/reports">Rapports</a>
            <a href="/export/tickets">Exporter tickets</a>
            <a href="/export/assets">Exporter equipements</a>
        </aside>

        <main class="main">
            {% with messages = get_flashed_messages() %}
                {% for message in messages %}
                    <div class="alert">{{ message }}</div>
                {% endfor %}
            {% endwith %}

            {{ content|safe }}
        </main>
    </body>
    </html>
    """, title=title, content=content)


@app.route("/")
def dashboard():
    con = db()
    try:
        tickets = con.execute(
            "SELECT * FROM tickets ORDER BY id DESC LIMIT 8"
        ).fetchall()
        assets = con.execute(
            "SELECT COUNT(*) FROM assets"
        ).fetchone()[0]
        total = con.execute(
            "SELECT COUNT(*) FROM tickets"
        ).fetchone()[0]
        opened = con.execute(
            "SELECT COUNT(*) FROM tickets WHERE status = 'Ouvert'"
        ).fetchone()[0]
        closed = con.execute(
            "SELECT COUNT(*) FROM tickets WHERE status = 'Ferme'"
        ).fetchone()[0]
    finally:
        con.close()

    rows = "".join(
        f"<tr><td>#{t['id']}</td><td>{t['title']}</td>"
        f"<td>{t['requester']}</td><td>{t['priority']}</td>"
        f"<td>{t['status']}</td><td>{t['created_at']}</td></tr>"
        for t in tickets
    )

    content = f"""
    <h1>Dashboard</h1>
    <p class="muted">Vue generale du support informatique.</p>

    <div class="grid">
        <div class="card">Total tickets<div class="number">{total}</div></div>
        <div class="card">Tickets ouverts<div class="number">{opened}</div></div>
        <div class="card">Tickets fermes<div class="number">{closed}</div></div>
        <div class="card">Equipements<div class="number">{assets}</div></div>
    </div>

    <div class="card">
        <h2>Tickets recents</h2>
        <table>
            <tr><th>ID</th><th>Titre</th><th>Demandeur</th>
            <th>Priorite</th><th>Statut</th><th>Date</th></tr>
            {rows or '<tr><td colspan="6">Aucun ticket disponible.</td></tr>'}
        </table>
    </div>
    """
    return page("Dashboard", content)


@app.route("/tickets", methods=["GET", "POST"])
def tickets():
    con = db()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        requester = request.form.get("requester", "Utilisateur").strip()
        priority = request.form.get("priority", "Normale")

        if not title:
            flash("Le titre est obligatoire.")
        else:
            con.execute("""
                INSERT INTO tickets
                (title, description, requester, priority, status, created_at)
                VALUES (?, ?, ?, ?, 'Ouvert', ?)
            """, (title, description, requester, priority, now()))
            con.commit()
            con.close()
            log_action("Creation ticket", title)
            flash("Ticket cree avec succes.")
            return redirect(url_for("tickets"))

    rows = con.execute(
        "SELECT * FROM tickets ORDER BY id DESC"
    ).fetchall()
    con.close()

    table_rows = "".join(
        f"<tr><td>#{t['id']}</td><td>{t['title']}</td>"
        f"<td>{t['requester']}</td><td>{t['priority']}</td>"
        f"<td>{t['status']}</td>"
        f"<td><form method='post' action='/tickets/{t['id']}/status'>"
        f"<select name='status'>"
        f"<option>Ouvert</option><option>En cours</option>"
        f"<option>Ferme</option></select>"
        f"<button>Modifier</button></form></td></tr>"
        for t in rows
    )

    content = f"""
    <h1>Gestion des tickets</h1>

    <div class="card">
        <h2>Nouveau ticket</h2>
        <form method="post">
            <label>Titre</label>
            <input name="title" required>

            <label>Description</label>
            <textarea name="description"></textarea>

            <label>Demandeur</label>
            <input name="requester" value="Utilisateur">

            <label>Priorite</label>
            <select name="priority">
                <option>Faible</option>
                <option selected>Normale</option>
                <option>Haute</option>
                <option>Critique</option>
            </select>

            <button>Creer le ticket</button>
        </form>
    </div>

    <div class="card">
        <h2>Liste des tickets</h2>
        <table>
            <tr><th>ID</th><th>Titre</th><th>Demandeur</th>
            <th>Priorite</th><th>Statut</th><th>Action</th></tr>
            {table_rows or '<tr><td colspan="6">Aucun ticket.</td></tr>'}
        </table>
    </div>
    """
    return page("Tickets", content)


@app.route("/tickets/<int:ticket_id>/status", methods=["POST"])
def update_ticket_status(ticket_id):
    status = request.form.get("status", "Ouvert")
    if status not in {"Ouvert", "En cours", "Ferme"}:
        return "Statut invalide", 400

    con = db()
    con.execute(
        "UPDATE tickets SET status = ? WHERE id = ?",
        (status, ticket_id)
    )
    con.commit()
    con.close()

    log_action("Modification ticket", f"Ticket #{ticket_id}: {status}")
    flash("Statut mis a jour.")
    return redirect(url_for("tickets"))


@app.route("/assets", methods=["GET", "POST"])
def assets():
    con = db()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if name:
            con.execute("""
                INSERT INTO assets
                (name, asset_type, serial_number, assigned_to, location, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                name,
                request.form.get("asset_type", "Ordinateur"),
                request.form.get("serial_number", ""),
                request.form.get("assigned_to", ""),
                request.form.get("location", ""),
                request.form.get("status", "En service"),
                now()
            ))
            con.commit()
            con.close()
            log_action("Ajout equipement", name)
            flash("Equipement ajoute.")
            return redirect(url_for("assets"))

    rows = con.execute(
        "SELECT * FROM assets ORDER BY id DESC"
    ).fetchall()
    con.close()

    table_rows = "".join(
        f"<tr><td>#{a['id']}</td><td>{a['name']}</td>"
        f"<td>{a['asset_type']}</td><td>{a['serial_number']}</td>"
        f"<td>{a['assigned_to']}</td><td>{a['location']}</td>"
        f"<td>{a['status']}</td></tr>"
        for a in rows
    )

    content = f"""
    <h1>Gestion des equipements</h1>
    <div class="card">
        <h2>Ajouter un equipement</h2>
        <form method="post">
            <label>Nom</label><input name="name" required>
            <label>Type</label>
            <select name="asset_type">
                <option>Ordinateur</option><option>Imprimante</option>
                <option>Serveur</option><option>Routeur</option>
                <option>Switch</option><option>Autre</option>
            </select>
            <label>Numero de serie</label><input name="serial_number">
            <label>Attribue a</label><input name="assigned_to">
            <label>Emplacement</label><input name="location">
            <label>Statut</label>
            <select name="status">
                <option>En service</option><option>En maintenance</option>
                <option>Hors service</option>
            </select>
            <button>Ajouter</button>
        </form>
    </div>
    <div class="card">
        <h2>Inventaire</h2>
        <table>
            <tr><th>ID</th><th>Nom</th><th>Type</th><th>Serie</th>
            <th>Utilisateur</th><th>Emplacement</th><th>Statut</th></tr>
            {table_rows or '<tr><td colspan="7">Aucun equipement.</td></tr>'}
        </table>
    </div>
    """
    return page("Equipements", content)


@app.route("/diagnostics")
def diagnostics():
    if psutil:
        cpu = psutil.cpu_percent(interval=0.2)
        ram = psutil.virtual_memory()
        disk = psutil.disk_usage(os.path.abspath(os.sep))

        ram_text = f"{ram.percent}% utilise"
        disk_text = f"{disk.percent}% utilise"
    else:
        cpu = "Indisponible"
        ram_text = "Installer psutil pour activer"
        disk_text = "Installer psutil pour activer"

    content = f"""
    <h1>Diagnostics systeme</h1>
    <div class="grid">
        <div class="card">Systeme<div class="number">{platform.system()}</div>
        <p>{platform.release()}</p></div>
        <div class="card">Processeur<div class="number">{cpu}</div></div>
        <div class="card">Memoire RAM<div class="number">{ram_text}</div></div>
        <div class="card">Disque<div class="number">{disk_text}</div></div>
    </div>
    """
    return page("Diagnostics", content)


@app.route("/network-test", methods=["GET", "POST"])
def network_test():
    result = ""

    if request.method == "POST":
        host = request.form.get("host", "").strip()

        if host and len(host) <= 253:
            try:
                ip = socket.gethostbyname(host)
                result = f"<div class='alert'>Resolution DNS reussie : {ip}</div>"
            except socket.gaierror:
                result = "<div class='alert'>Resolution DNS impossible.</div>"
        else:
            result = "<div class='alert'>Nom d'hote invalide.</div>"

    content = f"""
    <h1>Test reseau</h1>
    <div class="card">
        <h2>Resolution DNS</h2>
        <form method="post">
            <label>Nom d'hote</label>
            <input name="host" placeholder="example.com" required>
            <button>Tester</button>
        </form>
        {result}
    </div>
    """
    return page("Test reseau", content)


@app.route("/search", methods=["GET", "POST"])
def search():
    query = request.values.get("q", "").strip()
    ticket_rows = []
    asset_rows = []

    if query:
        con = db()
        pattern = f"%{query}%"

        ticket_rows = con.execute("""
            SELECT * FROM tickets
            WHERE title LIKE ? OR description LIKE ? OR requester LIKE ?
            ORDER BY id DESC
        """, (pattern, pattern, pattern)).fetchall()

        asset_rows = con.execute("""
            SELECT * FROM assets
            WHERE name LIKE ? OR serial_number LIKE ?
            OR assigned_to LIKE ? OR location LIKE ?
            ORDER BY id DESC
        """, (pattern, pattern, pattern, pattern)).fetchall()

        con.close()

    results = "".join(
        f"<tr><td>Ticket #{t['id']}</td><td>{t['title']}</td>"
        f"<td>{t['status']}</td></tr>"
        for t in ticket_rows
    )

    results += "".join(
        f"<tr><td>Equipement #{a['id']}</td><td>{a['name']}</td>"
        f"<td>{a['status']}</td></tr>"
        for a in asset_rows
    )

    content = f"""
    <h1>Recherche</h1>
    <div class="card">
        <form method="get">
            <input name="q" value="{query}" placeholder="Rechercher...">
            <button>Rechercher</button>
        </form>
        <table>
            <tr><th>Type</th><th>Resultat</th><th>Statut</th></tr>
            {results or '<tr><td colspan="3">Aucun resultat.</td></tr>'}
        </table>
    </div>
    """
    return page("Recherche", content)


@app.route("/statistics")
def statistics():
    con = db()
    try:
        total = con.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
        assets_total = con.execute("SELECT COUNT(*) FROM assets").fetchone()[0]

        statuses = con.execute("""
            SELECT status, COUNT(*) AS total
            FROM tickets GROUP BY status
        """).fetchall()

        priorities = con.execute("""
            SELECT priority, COUNT(*) AS total
            FROM tickets GROUP BY priority
        """).fetchall()
    finally:
        con.close()

    status_html = "".join(
        f"<tr><td>{r['status']}</td><td>{r['total']}</td></tr>"
        for r in statuses
    )

    priority_html = "".join(
        f"<tr><td>{r['priority']}</td><td>{r['total']}</td></tr>"
        for r in priorities
    )

    content = f"""
    <h1>Statistiques</h1>
    <div class="grid">
        <div class="card">Tickets<div class="number">{total}</div></div>
        <div class="card">Equipements<div class="number">{assets_total}</div></div>
    </div>
    <div class="grid">
        <div class="card"><h2>Par statut</h2>
        <table><tr><th>Statut</th><th>Total</th></tr>{status_html}</table></div>
        <div class="card"><h2>Par priorite</h2>
        <table><tr><th>Priorite</th><th>Total</th></tr>{priority_html}</table></div>
    </div>
    """
    return page("Statistiques", content)


@app.route("/logs")
def logs():
    con = db()
    try:
        rows = con.execute(
            "SELECT * FROM activity_logs ORDER BY id DESC LIMIT 100"
        ).fetchall()
    finally:
        con.close()

    table_rows = "".join(
        f"<tr><td>{r['created_at']}</td><td>{r['action']}</td>"
        f"<td>{r['details']}</td></tr>"
        for r in rows
    )

    return page("Journal", f"""
    <h1>Journal d'activite</h1>
    <div class="card">
        <table>
            <tr><th>Date</th><th>Action</th><th>Details</th></tr>
            {table_rows or '<tr><td colspan="3">Aucune activite.</td></tr>'}
        </table>
    </div>
    """)


@app.route("/reports")
def reports():
    total = count_rows("tickets")
    assets_total = count_rows("assets")
    logs_total = count_rows("activity_logs")

    return page("Rapports", f"""
    <h1>Rapports</h1>
    <div class="grid">
        <div class="card">Tickets<div class="number">{total}</div></div>
        <div class="card">Equipements<div class="number">{assets_total}</div></div>
        <div class="card">Activites<div class="number">{logs_total}</div></div>
    </div>
    <div class="card">
        <h2>Exportation des donnees</h2>
        <p><a class="btn" href="/export/tickets">Exporter les tickets CSV</a></p>
        <p><a class="btn" href="/export/assets">Exporter les equipements CSV</a></p>
    </div>
    """)


def export_table(table, filename):
    allowed = {"tickets", "assets"}
    if table not in allowed:
        return "Table non autorisee", 400

    con = db()
    try:
        cursor = con.execute(f"SELECT * FROM {table} ORDER BY id DESC")
        headers = [column[0] for column in cursor.description]
        rows = cursor.fetchall()
    finally:
        con.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)

    for row in rows:
        writer.writerow([row[column] for column in headers])

    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename={filename}"
        }
    )


@app.route("/export/tickets")
def export_tickets():
    return export_table("tickets", "tickets.csv")


@app.route("/export/assets")
def export_assets():
    return export_table("assets", "assets.csv")


@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "application": "IT Helpdesk Toolkit",
        "database": os.path.exists(DB),
        "timestamp": now()
    })


@app.errorhandler(404)
def not_found(error):
    return page("404", """
        <h1>404 - Page introuvable</h1>
        <p>La page demandee n'existe pas.</p>
        <a class="btn" href="/">Retour au dashboard</a>
    """), 404


@app.errorhandler(500)
def server_error(error):
    app.logger.exception("Erreur interne")
    return page("Erreur", """
        <h1>Erreur interne</h1>
        <p>Une erreur est survenue. Consultez les logs du serveur.</p>
        <a class="btn" href="/">Retour</a>
    """), 500


init_db()


if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=False
    )