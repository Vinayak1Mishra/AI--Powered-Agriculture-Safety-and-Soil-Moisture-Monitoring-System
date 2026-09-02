from flask import Flask, jsonify

app = Flask(__name__)

data_store = {
    "animal": "0",
    "bird": "0",
    "fire": "0",
    "moisture": "0",
    "intruder": "0",
    "temperature": "0",
    "humidity": "0"
}

@app.route("/update/<type>/<value>")
def update(type, value):
    if type in data_store:
        data_store[type] = value
    return "OK"

@app.route("/data")
def data():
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

/* CARD */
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

.card:active {
    transform: scale(0.95);
    box-shadow: 0 0 10px #00ffe0 inset;
}

/* ICON GLOW */
.icon {
    font-size: 40px;
    color: #00ffe0;
    text-shadow: 0 0 5px #00ffe0, 0 0 20px #00ffe0;
    animation: pulse 2s infinite;
}

@keyframes pulse {
    0% { transform: scale(1); }
    50% { transform: scale(1.15); }
    100% { transform: scale(1); }
}

.label {
    font-size: 14px;
    opacity: 0.7;
}

.value {
    font-size: 18px;
}

/* GRAPH BOX */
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

/* PARTICLE CANVAS */
#particleCanvas {
    position: fixed;
    top: 0;
    left: 0;
    pointer-events: none;
    z-index: 999;
}
</style>
</head>

<body>

<h1>AI Smart Agriculture System</h1>

<div class="container">

<div class="card">
<i class="fas fa-cow icon"></i>
<div class="value" id="animal">0</div>
<div class="label">Animals</div>
</div>

<div class="card">
<i class="fas fa-dove icon"></i>
<div class="value" id="bird">0</div>
<div class="label">Birds</div>
</div>

<div class="card">
<i class="fas fa-fire icon"></i>
<div class="value" id="fire">Safe</div>
<div class="label">Fire</div>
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

<div class="card">
<i class="fas fa-user-secret icon"></i>
<div class="value" id="intruder">Owner</div>
<div class="label">Security</div>
</div>

</div>

<div class="graphBox">
<canvas id="tempCanvas"></canvas>
</div>

<div class="graphBox">
<canvas id="humCanvas"></canvas>
</div>

<canvas id="particleCanvas"></canvas>

<script>
// GRAPH SETUP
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
function drawUltra(ctx, data, scale){
    ctx.clearRect(0,0,900,250);

    ctx.strokeStyle = "rgba(0,255,224,0.1)";
    for(let i=0;i<900;i+=25){
        ctx.beginPath();
        ctx.moveTo(i,0);
        ctx.lineTo(i,250);
        ctx.stroke();
    }

    // ? Y-AXIS VALUES (NEW)
    ctx.fillStyle = "#00ffe0";
    ctx.font = "10px Arial";
    for(let i=0;i<=5;i++){
        let val = i * 10;
        let y = 250 - (val * scale);
        ctx.fillText(val, 5, y);
    }

    ctx.beginPath();
    ctx.strokeStyle = "#00ffe0";
    ctx.lineWidth = 3;
    ctx.shadowBlur = 15;
    ctx.shadowColor = "#00ffe0";

    data.forEach((v,i)=>{
        let y = 250 - (v * scale);
        if(i===0) ctx.moveTo(i,y);
        else ctx.lineTo(i,y);
    });

    ctx.stroke();
    ctx.shadowBlur = 0;

    data.forEach((v,i)=>{
        let y = 250 - (v * scale);
        ctx.beginPath();
        ctx.strokeStyle = "rgba(0,255,224,0.3)";
        ctx.moveTo(i,250);
        ctx.lineTo(i,y);
        ctx.stroke();
    });

    // ? LAST VALUE SHOW (NEW)
    if(data.length > 0){
        let last = data[data.length-1];
        let y = 250 - (last * scale);

        ctx.fillStyle = "#ffffff";
        ctx.font = "14px Arial";
        ctx.fillText(last.toFixed(1), data.length + 8, y);
    }

    // (arrow wala part same hi rehne diya)
    if(data.length > 0){
        let lastX = data.length;
        let lastY = 250 - (data[data.length-1] * scale);

        ctx.fillStyle = "#00ffe0";
        ctx.beginPath();
        ctx.moveTo(lastX+5, lastY);
        ctx.lineTo(lastX-10, lastY-6);
        ctx.lineTo(lastX-10, lastY+6);
        ctx.closePath();
        ctx.fill();
    }
}

// DATA UPDATE
function updateData(){
fetch('/data')
.then(res=>res.json())
.then(data=>{

let t = parseFloat(data.temperature || 0);
let h = parseFloat(data.humidity || 0);
let m = parseFloat(data.moisture || 0);

document.getElementById("animal").innerText = data.animal || 0;
document.getElementById("bird").innerText = data.bird || 0;
document.getElementById("fire").innerText = data.fire=="1"?"ALERT":"Safe";
document.getElementById("moistureText").innerText = m + "%";
document.getElementById("tempText").innerText = t.toFixed(1) + " degC";
document.getElementById("humText").innerText = h + "%";
document.getElementById("intruder").innerText = data.intruder=="1"?"Intruder":"Owner";

tempData.push(t);
humData.push(h);

if(tempData.length > 900){
    tempData.shift();
    humData.shift();
}

drawUltra(tempCtx, tempData, 4);
drawUltra(humCtx, humData, 2);

});
}
setInterval(updateData, 100);

// PARTICLE EFFECT
const canvasP = document.getElementById("particleCanvas");
const ctxP = canvasP.getContext("2d");

canvasP.width = window.innerWidth;
canvasP.height = window.innerHeight;

let particles = [];

class Particle {
    constructor(x,y){
        this.x = x;
        this.y = y;
        this.size = Math.random()*4+1;
        this.speedX = (Math.random()-0.5)*2;
        this.speedY = (Math.random()-0.5)*2;
        this.life = 50;
    }
    update(){
        this.x += this.speedX;
        this.y += this.speedY;
        this.life--;
    }
    draw(){
        ctxP.fillStyle="#00ffe0";
        ctxP.shadowBlur=10;
        ctxP.shadowColor="#00ffe0";
        ctxP.beginPath();
        ctxP.arc(this.x,this.y,this.size,0,Math.PI*2);
        ctxP.fill();
        ctxP.shadowBlur=0;
    }
}

function createParticles(x,y){
    for(let i=0;i<8;i++){
        particles.push(new Particle(x,y));
    }
}

function animateParticles(){
    ctxP.clearRect(0,0,canvasP.width,canvasP.height);

    particles.forEach((p,i)=>{
        p.update();
        p.draw();
        if(p.life<=0){
            particles.splice(i,1);
        }
    });

    requestAnimationFrame(animateParticles);
}
animateParticles();

document.querySelectorAll(".card").forEach(card=>{
    card.addEventListener("mousemove",(e)=>{
        createParticles(e.clientX,e.clientY);
    });
});
</script>

</body>
</html>
"""
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)
