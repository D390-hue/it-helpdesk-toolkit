import app
import traceback

app.app.testing = True
client = app.app.test_client()

for route in ["/export/tickets", "/export/assets"]:
    print("\n===== DIAGNOSTIC", route, "=====")
    try:
        response = client.get(route)
        print("HTTP :", response.status_code)
        print("Content-Type :", response.content_type)
        print("Réponse :", response.get_data(as_text=True)[:500])
    except Exception:
        traceback.print_exc()
