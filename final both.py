import cv2
import numpy as np
import requests
import time

# ---------------- SERVER ----------------
SERVER_URL = "http://192.168.31.188:5000"

# ---------------- TELEGRAM ----------------
BOT_TOKEN = "YOUR_BOT_TOKEN"
CHAT_ID = "YOUR_CHAT_ID"

def send_telegram_alert(message, image=None):
    try:
        requests.get(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                     params={"chat_id": CHAT_ID, "text": message})

        if image is not None:
            cv2.imwrite("alert.jpg", image)
            with open("alert.jpg", "rb") as f:
                requests.post(
                    f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto",
                    data={"chat_id": CHAT_ID},
                    files={"photo": f}
                )
    except Exception as e:
        print("Telegram Error:", e)

# ---------------- FACE ----------------
recognizer = cv2.face.LBPHFaceRecognizer_create()
recognizer.read("face_model.yml")

face_cascade = cv2.CascadeClassifier("haarcascade_frontalface_default.xml")

# ---------------- MOBILENET SSD ----------------
classNames = [
    "background","aeroplane","bicycle","bird","boat","bottle","bus","car","cat",
    "chair","cow","diningtable","dog","horse","motorbike","person","pottedplant",
    "sheep","sofa","train","tvmonitor"
]

net = cv2.dnn.readNetFromCaffe(
    'deploy.prototxt',
    'mobilenet_iter_73000.caffemodel'
)

# ---------------- CAMERA ----------------
cap = cv2.VideoCapture(0)

if not cap.isOpened():
    print("Camera NOT opened")
    exit()
else:
    print("Camera Started")

cap.set(3, 320)
cap.set(4, 240)

last_update = time.time()
last_alert_time = 0

print("SYSTEM STARTED")

# ---------------- LOOP ----------------
while True:
    ret, img = cap.read()
    if not ret:
        continue

    detected_animals = []
    detected_birds = []
    fireDetected = False
    intruder = 0

    # ---------------- FACE (UPDATED) ----------------
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.equalizeHist(gray)

    faces = face_cascade.detectMultiScale(gray, 1.2, 5)

    for (x,y,w,h) in faces:

        if w < 80 or h < 80:
            continue

        face_img = gray[y:y+h, x:x+w]
        face_img = cv2.resize(face_img, (200,200))

        try:
            id, conf = recognizer.predict(face_img)

            print("CONF:", conf)

            # ?? ONLY 2 STATES
            if conf < 68:
                label = "OWNER"
                color = (0,255,0)

            else:
                label = "INTRUDER"
                color = (0,0,255)
                intruder = 1

            cv2.rectangle(img,(x,y),(x+w,y+h),color,2)
            cv2.putText(img,label,(x,y-10),
                        cv2.FONT_HERSHEY_SIMPLEX,0.7,color,2)

        except:
            continue

    # ---------------- FIRE ----------------
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (0,150,220), (20,255,255))
    fire_pixels = cv2.countNonZero(mask)
    fireDetected = fire_pixels > 12000

    if fireDetected:
        cv2.putText(img, "FIRE DETECTED", (10,90),
                    cv2.FONT_HERSHEY_SIMPLEX,0.8,(0,0,255),2)
 # ---------------- OBJECT DETECTION ----------------
    if not fireDetected:
        img = cv2.GaussianBlur (img,(3,3),0)

        blob = cv2.dnn.blobFromImage(img, 0.007843, (300,300), 127.5)
        net.setInput(blob)
        detections = net.forward()

        h, w = img.shape[:2]

        for i in range(detections.shape[2]):
            confidence = detections[0,0,i,2]

            if confidence > 0.6:

                classId = int(detections[0,0,i,1])
                label_name = classNames[classId]

                if label_name == "person":
                    continue

                box = detections[0,0,i,3:7] * [w,h,w,h]
                (x1,y1,x2,y2) = box.astype("int")

                area = (x2-x1)*(y2-y1)

                if area < 1500:
                    continue

                if label_name in ["dog","cat","cow","horse","sheep"]:
                    detected_animals.append(1)
                    cv2.rectangle(img,(x1,y1),(x2,y2),(0,255,0),2)

                elif label_name == "bird":
                    detected_birds.append(1)
                    cv2.rectangle(img,(x1,y1),(x2,y2),(255,0,0),2)

    # ---------------- COUNT ----------------
    animal_count = len(detected_animals)
    bird_count = len(detected_birds)

    # ---------------- TELEGRAM ----------------
    if time.time() - last_alert_time > 20:

        if fireDetected:
            send_telegram_alert("FIRE DETECTED!", img)

        elif intruder == 1:
            send_telegram_alert("UNKNOWN PERSON!", img)

        elif animal_count >= 1:
            send_telegram_alert(f"{animal_count} Animals Detected", img)

        elif bird_count >= 1:
            send_telegram_alert(f"{bird_count} Birds Detected", img)

        last_alert_time = time.time()

    # ---------------- DISPLAY ----------------
    cv2.putText(img, f"Animals: {animal_count}", (10,30),
                cv2.FONT_HERSHEY_SIMPLEX,0.7,(0,255,0),2)

    cv2.putText(img, f"Birds: {bird_count}", (10,60),
                cv2.FONT_HERSHEY_SIMPLEX,0.7,(255,0,0),2)

    # ---------------- SERVER ----------------
    if time.time() - last_update > 1:
        try:
            requests.get(f"{SERVER_URL}/update/animal/{animal_count}")
            requests.get(f"{SERVER_URL}/update/bird/{bird_count}")
            requests.get(f"{SERVER_URL}/update/fire/{int(fireDetected)}")
            requests.get(f"{SERVER_URL}/update/intruder/{intruder}")
            last_update = time.time()
        except:
            pass

    cv2.imshow("AI Agriculture System", img)

    if cv2.waitKey(1) == 27:
        break

cap.release()
cv2.destroyAllWindows()


# server code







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

/* ?? ALERT MODE */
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

/* GRAPH */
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

<div class="card" id="intruderCard">
<i class="fas fa-user-secret icon"></i>
<div class="value" id="intruder">Owner</div>
<div class="label" id="intruderLabel">Security</div>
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
// GRAPH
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

    // ?? GRID
    ctx.strokeStyle = "rgba(0,255,224,0.15)";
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

    // ?? Y AXIS VALUES
    ctx.fillStyle = "#00ffe0";
    ctx.font = "10px Arial";
    for(let i=0;i<=5;i++){
        let val = i * 10;
        let y = 250 - (val * scale);
        ctx.fillText(val, 5, y);
    }

    // ?? LINE GRAPH (Glow)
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

    // ?? LAST VALUE + ARROW
    if(data.length > 0){
        let last = data[data.length-1] || 0;
        let x = data.length;
        let y = 250 - (last * scale);

        // VALUE
        ctx.fillStyle = "#ffffff";
        ctx.font = "14px Arial";
        ctx.fillText(last.toFixed(1), x + 10, y);

        // ARROW
        ctx.fillStyle = "#00ffe0";
        ctx.beginPath();
        ctx.moveTo(x+5, y);
        ctx.lineTo(x-10, y-6);
        ctx.lineTo(x-10, y+6);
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

// values
document.getElementById("animal").innerText = data.animal || 0;
document.getElementById("bird").innerText = data.bird || 0;
document.getElementById("fire").innerText = data.fire=="1"?"ALERT":"Safe";
document.getElementById("moistureText").innerText = m + "%";
document.getElementById("tempText").innerText = t.toFixed(1) + " degC";
document.getElementById("humText").innerText = h + "%";
document.getElementById("intruder").innerText = data.intruder=="1"?"Intruder":"Owner";

// ?? ALERT LOGIC

// animal
if(parseInt(data.animal) > 0){
    animalLabel.innerText = "Detected";
    animalCard.classList.add("alert");
}else{
    animalLabel.innerText = "Animals";
    animalCard.classList.remove("alert");
}

// bird
if(parseInt(data.bird) > 0){
    birdLabel.innerText = "Detected";
    birdCard.classList.add("alert");
}else{
    birdLabel.innerText = "Birds";
    birdCard.classList.remove("alert");
}

// fire
if(data.fire == "1"){
    fireLabel.innerText = "Detected";
    fireCard.classList.add("alert");
}else{
    fireLabel.innerText = "Fire";
    fireCard.classList.remove("alert");
}

// intruder
if(data.intruder == "1"){
    intruderLabel.innerText = "Detected";
    intruderCard.classList.add("alert");
}else{
    intruderLabel.innerText = "Security";
    intruderCard.classList.remove("alert");
}

// graph
tempData.push(isNaN(t) ? 0 : t);
humData.push(isNaN(h) ? 0 : h);

if(tempData.length > 900){
    tempData.shift();
    humData.shift();
}

drawUltra(tempCtx, tempData, 4);
drawUltra(humCtx, humData, 2);

});
}
setInterval(updateData, 100);
</script>

</body>
</html>
"""
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, threaded=True)
