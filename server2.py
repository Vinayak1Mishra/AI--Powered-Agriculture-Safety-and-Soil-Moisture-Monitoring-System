from flask import Flask, jsonify

app = Flask(__name__)

# ---------------- DATA STORE ----------------
data_store = {
    "animal": "0",
    "bird": "0",
    "fire": "0",
    "moisture": "0",
    "intruder": "0"
}

# ---------------- UPDATE API ----------------
@app.route("/update/<type>/<value>")
def update(type, value):
    if type in data_store:
        data_store[type] = value
    return "OK"

# ---------------- DATA API ----------------
@app.route("/data")
def data():
    return jsonify(data_store)

# ---------------- MAIN UI ----------------
@app.route("/")
def home():
    return """
<!DOCTYPE html>
<html>
<head>
<title>AI Smart Agriculture</title>

<link rel="stylesheet"
href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.0/css/all.min.css">

<style>
body {
    margin: 0;
    font-family: Arial;
    background: black;
    color: #00ffe0;
    text-align: center;
}

h1 {
    margin-top: 20px;
    border: 2px solid #00ffe0;
    padding: 12px 30px;
    border-radius: 15px;
    box-shadow: 0 0 25px #00ffe0;
    display: inline-block;
}

.container {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 30px;
    margin-top: 40px;
}

.card {
    width: 220px;
    height: 170px;
    border-radius: 15px;
    background: rgba(0,255,200,0.05);
    border: 1px solid #00ffe0;
    box-shadow: 0 0 25px #00ffe0;
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    transition: 0.3s;
}

.card:hover {
    transform: scale(1.08);
    box-shadow: 0 0 40px #00ffe0;
}

.icon {
    font-size: 45px;
    margin-bottom: 5px;
}

.value {
    font-size: 22px;
    margin-top: 5px;
}

.safe {
    color: #00ff88;
}

.danger {
    color: red;
    text-shadow: 0 0 10px red;
}
</style>
</head>

<body>

<h1>AI Smart Agriculture System</h1>

<div class="container">

<div class="card">
<i class="fas fa-cow icon"></i>
<div>Animals</div>
<div id="animal" class="value">0</div>
</div>

<div class="card">
<i class="fas fa-dove icon"></i>
<div>Birds</div>
<div id="bird" class="value">0</div>
</div>

<div class="card">
<i class="fas fa-fire icon"></i>
<div>Fire</div>
<div id="fire" class="value safe">Safe</div>
</div>

<div class="card">
<i class="fas fa-seedling icon"></i>
<div>Moisture</div>
<div id="moisture" class="value">0</div>
</div>

<div class="card">
<i class="fas fa-user-secret icon"></i>
<div>Security</div>
<div id="intruder" class="value safe">Owner</div>
</div>

</div>

<audio id="alarmSound" src="https://www.soundjay.com/buttons/beep-07.mp3"></audio>

<script>
let lastFire = "0";
let lastIntruder = "0";

function updateData() {
    fetch('/data')
    .then(res => res.json())
    .then(data => {

        // ANIMAL
        document.getElementById("animal").innerText =
            data.animal == "0" ? "0" : data.animal + " Detected";

        // BIRD
        document.getElementById("bird").innerText =
            data.bird == "0" ? "0" : data.bird + " Detected";
             // FIRE
        let fireEl = document.getElementById("fire");
        if (data.fire == "1") {
            fireEl.innerText = "ALERT";
            fireEl.className = "value danger";

            if (lastFire == "0") {
                document.getElementById("alarmSound").play();
            }
        } else {
            fireEl.innerText = "Safe";
            fireEl.className = "value safe";
        }
        lastFire = data.fire;

        // MOISTURE
        document.getElementById("moisture").innerText = data.moisture;

        // INTRUDER
        let intruderEl = document.getElementById("intruder");
        if (data.intruder == "1") {
            intruderEl.innerText = "Intruder";
            intruderEl.className = "value danger";

            if (lastIntruder == "0") {
                document.getElementById("alarmSound").play();
            }
        } else {
            intruderEl.innerText = "Owner";
            intruderEl.className = "value safe";
        }
        lastIntruder = data.intruder;

    });
}

setInterval(updateData, 1000);
updateData();
</script>

</body>
</html>
"""

# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
