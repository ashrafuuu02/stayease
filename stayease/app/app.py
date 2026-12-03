from flask import Flask, render_template

app = Flask(__name__)

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/rooms")
def rooms():
    return "Rooms working"

@app.route("/tenants")
def tenants():
    return "Tenants Page"

@app.route("/payments")
def payments():
    return "Payments Page"

if __name__ == "__main__":
    app.run(debug=True)
