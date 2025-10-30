from api.index import create_app
import os
import sys

# Check if running Flask CLI commands (e.g., db upgrade)
cli_mode = any(arg in sys.argv for arg in ["db", "shell", "run"])

app = create_app(cli_mode=cli_mode)

if __name__ == "__main__":
    # Use environment variables for host/port if available, otherwise default
    host = os.environ.get("FLASK_RUN_HOST", "0.0.0.0")
    port = int(os.environ.get("FLASK_RUN_PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "True").lower() == "true"

    app.run(debug=debug, host=host, port=port)
