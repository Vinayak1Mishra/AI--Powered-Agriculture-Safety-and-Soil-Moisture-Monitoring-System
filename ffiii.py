from flask import Flask, jsonify
import time
last_update_time = time.time()
app = Flask(__name__)

data_store = {
    "animal": "0",
    "bird": "0",
    "fire": "0",
    "moisture": "0",
    "intruder": "0",
    "temperature": "0",
    "humidity": "0",
    "pump": "0"
}

@app.route("/update/<type>/<value>")
def update(type, value):
    global last_update_time
    if type in data_store:
        data_store[type] = value
        last_update_time = time.time()
    return "OK"

@app.route("/data")
def data():
    if time.time() - last_update_time > 10:
        return jsonify({
            "animal": "0",
            "bird": "0",
            "fire": "0",
            "moisture": "0",
            "intruder": "0",
            "temperature": "0",
            "humidity": "0",
            "pump": "0"
        })
    return jsonify(data_store)

@app.route("/")
def home():
    return """
<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<title>AI Smart Agriculture</title>

<link rel="stylesheet"
href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.0/css/all.min.css">

<style>
body {
    background: black;
    color: #00ffe0;
    text-align: center;
    font-family: Arial;
}

h1 {
    border: 2px solid #00ffe0;
    padding: 10px;
    border-radius: 10px;
    box-shadow: 0 0 20px #00ffe0;
}

.container {
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: 20px;
}

.card {
    width: 200px;
    height: 200px;
    border-radius: 15px;
    box-shadow: 0 0 20px #00ffe0;
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    transition: 0.3s;
}

.card:hover {
    transform: translateY(-8px) scale(1.05);
    box-shadow: 0 0 40px #00ffe0;
}

.icon {
    font-size: 40px;
    color: #00ffe0;
    text-shadow: 0 0 5px #00ffe0, 0 0 20px #00ffe0;
}

.label {
    font-size: 14px;
    opacity: 0.7;
}

.value {
    font-size: 18px;
}

.alert {
    box-shadow: 0 0 25px red !important;
    border: 1px solid red;
}

.alert .icon {
    color: red !important;
    text-shadow: 0 0 10px red, 0 0 25px red;
}

.alert .value {
    color: red !important;
}

.graphBox {
    margin: 20px auto;
    width: 90%;
    max-width: 900px;
    height: 250px;
    border-radius: 15px;
    box-shadow: 0 0 25px #00ffe0;
}

canvas {
    width: 100%;
    height: 100%;
}
</style>
</head>

<body>

<h1>AI Smart Agriculture System</h1>

<div class="container">

<div class="card" id="animalCard">
<i class="fas fa-cow icon"></i>
<div class="value" id="animal">0</div>
<div class="label" id="animalLabel">Animals</div>
</div>

<div class="card" id="birdCard">
<i class="fas fa-dove icon"></i>
<div class="value" id="bird">0</div>
<div class="label" id="birdLabel">Birds</div>
</div>

<div class="card" id="intruderCard">
<i class="fas fa-user-secret icon"></i>
<div class="value" id="intruder">Owner</div>
<div class="label" id="intruderLabel">Security</div>
</div>

<div class="card" id="fireCard">
<i class="fas fa-fire icon"></i>
<div class="value" id="fire">Safe</div>
<div class="label" id="fireLabel">Fire</div>
</div>

<div class="card">
<i class="fas fa-seedling icon"></i>
<div class="value" id="moistureText">0%</div>
<div class="label">Soil</div>
</div>

<div class="card">
<i class="fas fa-temperature-high icon"></i>
<div class="value" id="tempText">0 degC</div>
<div class="label">Temperature</div>
</div>

<div class="card">
<i class="fas fa-cloud icon"></i>
<div class="value" id="humText">0%</div>
<div class="label">Humidity</div>
</div>

<div class="card" id="pumpCard">
<i class="fas fa-water icon"></i>
<div class="value" id="pump">OFF</div>
<div class="label" id="pumpLabel">Water Pump</div>
</div>

</div>
<h3>Temperature Graph</h3>
<div class="graphBox">
<canvas id="tempCanvas"></canvas>
</div>

<h3>Humidity Graph</h3>
<div class="graphBox">
<canvas id="humCanvas"></canvas>
</div>

<script>

const tempCanvas = document.getElementById("tempCanvas");
const tempCtx = tempCanvas.getContext("2d");

const humCanvas = document.getElementById("humCanvas");
const humCtx = humCanvas.getContext("2d");

tempCanvas.width = 900;
tempCanvas.height = 250;

humCanvas.width = 900;
humCanvas.height = 250;

let tempData = [];
let humData = [];

let phase = 0;

function drawUltra(ctx, data, scale, type){
    ctx.clearRect(0,0,900,250);

    // GRID (same)
    ctx.strokeStyle = "rgba(0,255,224,0.08)";
    for(let i=0;i<900;i+=50){
        ctx.beginPath();
        ctx.moveTo(i,0);
        ctx.lineTo(i,250);
        ctx.stroke();
    }

    for(let i=0;i<250;i+=50){
        ctx.beginPath();
        ctx.moveTo(0,i);
        ctx.lineTo(900,i);
        ctx.stroke();
    }

    // AXIS (same)
    ctx.fillStyle = "#00ffe0";
    ctx.font = "10px Arial";
    for(let i=0;i<=5;i++){
        let val = i * 10;
        let y = 250 - (val * scale);
        ctx.fillText(val, 5, y);
    }

    // COLORS
    let lineColor, glowColor;

    if(type === "temp"){
        lineColor = "rgb(255,80,80)";
        glowColor = "rgba(255,0,0,0.9)";
    }else{
        lineColor = "rgb(0,120,255)";
        glowColor = "rgba(0,0,255,0.9)";
    }

    let points = data.map((v,i)=>({
        x: i * (900 / data.length),
        y: 250 - (v * scale)
    }));

    // ?? FILL (GLOW UNDER LINE)
    ctx.beginPath();
    if(points.length > 0){
        ctx.moveTo(points[0].x,250);

        for(let i=0;i<points.length;i++){
            ctx.lineTo(points[i].x,points[i].y);
        }

        ctx.lineTo(points[points.length-1].x,250);
        ctx.closePath();
        let gradient = ctx.createLinearGradient(0,0,0,250);
gradient.addColorStop(0, glowColor);
gradient.addColorStop(1, "rgba(0,0,0,0)");

// ?? IMPORTANT: shadow for fill
ctx.shadowBlur = 40;
ctx.shadowColor = glowColor;

ctx.fillStyle = gradient;
ctx.globalAlpha = 0.35;
ctx.fill();

ctx.shadowBlur = 0;
ctx.globalAlpha = 1;

        
    }

    // ?? ANIMATED LINE
    let glowPulse = 20 + Math.sin(phase) * 10;

    ctx.beginPath();
    ctx.strokeStyle = lineColor;
    ctx.lineWidth = 3;
    ctx.shadowBlur = glowPulse;
    ctx.shadowColor = glowColor;

    for(let i=0;i<points.length-1;i++){
        let p0 = points[i];
        let p1 = points[i+1];
        let cx = (p0.x + p1.x)/2;

        if(i===0) ctx.moveTo(p0.x,p0.y);
        ctx.quadraticCurveTo(p0.x,p0.y,cx,(p0.y+p1.y)/2);
    }

    ctx.stroke();
    ctx.shadowBlur = 0;

    // ?? MOVING DOT
    if(points.length > 0){
        let last = points[points.length-1];

        ctx.beginPath();
        ctx.arc(last.x, last.y, 4, 0, Math.PI*2);
        ctx.fillStyle = "#ffffff";
        ctx.shadowBlur = 15;
        ctx.shadowColor = lineColor;
        ctx.fill();
        ctx.shadowBlur = 0;
    }

    // LAST VALUE (same)
    if(data.length > 0){
        let last = data[data.length-1];
        let x = 900;
        let y = 250 - (last * scale);

        ctx.fillStyle = "#ffffff";
        ctx.font = "14px Arial";
        ctx.fillText(last.toFixed(1), x-60, y);
    }

    phase += 0.1;
}

function updateData(){
fetch('/data')
.then(res=>res.json())
.then(data=>{

let t = parseFloat(data.temperature || 0);
let h = parseFloat(data.humidity || 0);
let m = parseFloat(data.moisture || 0);

// OFF DETECT
let isOffline = (data.temperature=="0" && data.humidity=="0" && data.moisture=="0");

// VALUES UPDATE (always)
document.getElementById("animal").innerText = data.animal || 0;
document.getElementById("bird").innerText = data.bird || 0;
document.getElementById("fire").innerText = data.fire=="1"?"ALERT":"Safe";
document.getElementById("moistureText").innerText = m + "%";
document.getElementById("tempText").innerText = t.toFixed(1) + " degC";
document.getElementById("humText").innerText = h + "%";
document.getElementById("intruder").innerText = data.intruder=="1"?"Intruder":"Owner";
document.getElementById("pump").innerText = data.pump=="1" ? "ON" : "OFF";

// ALERT RESET (optional safe)
if(isOffline){
    animalCard.classList.remove("alert");
    birdCard.classList.remove("alert");
    fireCard.classList.remove("alert");
    intruderCard.classList.remove("alert");
    pumpCard.classList.remove("alert");
}

// ?? GRAPH LOGIC (MAIN FIX)

// ?? OFF ? push 0 continuously
if(isOffline){
    tempData.push(0);
    humData.push(0);
}else{
    // ?? ON ? real data
    if(!isNaN(t)) tempData.push(t);
    if(!isNaN(h)) humData.push(h);
}

// limit
if(tempData.length > 900){
    tempData.shift();
    humData.shift();
}

// draw
drawUltra(tempCtx, tempData, 4, "temp");
drawUltra(humCtx, humData, 2, "hum");

});
}
function animate(){
    updateData();
    requestAnimationFrame(animate);
}
animate();

</script>

</body>
</html>
"""

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)
