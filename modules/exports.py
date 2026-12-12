import csv
import os
import sqlite3
from datetime import datetime
from flask import Response

def export_tickets(database):
    db = sqlite3.connect(database)
    rows = db.execute("""
        SELECT id, title, category, priority, status, description, created_at
        FROM tickets ORDER BY id DESC
    """).fetchall()
    db.close()

    import io
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["ID", "Titre", "Categorie", "Priorite", "Statut", "Description", "Date"])
    writer.writerows(rows)

    return output.getvalue()

def export_assets(database):
    db = sqlite3.connect(database)
    rows = db.execute("""
        SELECT id, name, asset_type, owner, ip_address, status, created_at
        FROM assets ORDER BY id DESC
    """).fetchall()
    db.close()

    import io
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["ID", "Nom", "Type", "Utilisateur", "IP", "Etat", "Date"])
    writer.writerows(rows)

    return output.getvalue()
