import cv2
import numpy as np
import requests
import time

# ---------------- SERVER ----------------
SERVER_URL = "http://192.168.31.188:5000"

# ---------------- TELEGRAM ----------------
BOT_TOKEN = "8753098247:AAEDfrv8nE7XMzU_qERG9tAVI5HGVeH_64Q"
CHAT_ID = "7653283026"

def send_telegram_alert(message, image=None):
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        requests.get(url, params={"chat_id": CHAT_ID, "text": message})

        if image is not None:
            cv2.imwrite("alert.jpg", image)
            url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
            files = {"photo": open("alert.jpg", "rb")}
            requests.post(url, data={"chat_id": CHAT_ID}, files=files)

    except Exception as e:
        print("Telegram Error:", e)

# ---------------- FACE ----------------
recognizer = cv2.face.LBPHFaceRecognizer_create()
recognizer.read("face_model.yml")

face_cascade = cv2.CascadeClassifier(
    "haarcascade_frontalface_default.xml"
)
# ---------------- OBJECT MODEL ----------------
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
cap.set(3, 320)
cap.set(4, 240)

print("FAST MODE ON ??")

last_update = time.time()
last_alert_time = 0
frame_skip = 2

while True:
    ret, img = cap.read()
    if not ret:
        continue

    animal_count = 0
    bird_count = 0
    fireDetected = False
    intruder = 0

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # ---------------- FACE (UPDATED ONLY) ----------------
    faces = face_cascade.detectMultiScale(gray, 1.2, 5)

    for (x,y,w,h) in faces:
        face_img = gray[y:y+h, x:x+w]
        face_img = cv2.resize(face_img, (200,200))   # ?? IMPORTANT

        try:
            id, conf = recognizer.predict(face_img)

            if conf < 50:   # ?? better accuracy
                label = "OWNER"
                color = (0,255,0)
            else:
                label = "INTRUDER"   # ?? clean name
                color = (0,0,255)
                intruder = 1

        except:
            continue

        cv2.rectangle(img,(x,y),(x+w,y+h),color,2)
        cv2.putText(img,label,(x,y-10),
                    cv2.FONT_HERSHEY_SIMPLEX,0.7,color,2)

    # ---------------- OBJECT DETECTION ----------------
    if int(time.time()*10) % frame_skip == 0:

        (h, w) = img.shape[:2]

        blob = cv2.dnn.blobFromImage(img, 0.007843, (300,300), 127.5)
        net.setInput(blob)
        detections = net.forward()

        for i in range(detections.shape[2]):
            confidence = detections[0,0,i,2]

            if confidence > 0.75:
                classId = int(detections[0,0,i,1])
                label_name = classNames[classId]

                if label_name == "person":
                    continue

                box = detections[0,0,i,3:7] * [w,h,w,h]
                (x1,y1,x2,y2) = box.astype("int")

                if label_name in ["dog","cat","cow","horse","sheep"]:
                    animal_count += 1
                    cv2.rectangle(img,(x1,y1),(x2,y2),(0,255,0),2)

                elif label_name == "bird":
                    bird_count += 1
                    cv2.rectangle(img,(x1,y1),(x2,y2),(255,0,0),2)
  # ---------------- FIRE ----------------
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (0,120,200), (35,255,255))
    fireDetected = cv2.countNonZero(mask) > 12000

    if fireDetected:
        cv2.putText(img, "?? FIRE", (10,90),
                    cv2.FONT_HERSHEY_SIMPLEX,0.8,(0,0,255),2)
 # ---------------- TELEGRAM ALERT ----------------
    if time.time() - last_alert_time > 10:

        if fireDetected:
            send_telegram_alert("?? FIRE DETECTED!", img)
            last_alert_time = time.time()

        elif intruder == 1:
            send_telegram_alert("?? UNKNOWN PERSON DETECTED!", img)
            last_alert_time = time.time()

        elif animal_count > 0:
            send_telegram_alert(f"?? {animal_count} Animal Detected", img)
            last_alert_time = time.time()

        elif bird_count > 0:
            send_telegram_alert(f"?? {bird_count} Bird Detected", img)
            last_alert_time = time.time()

    # ---------------- DISPLAY ----------------
    cv2.putText(img, f"Animals: {animal_count}", (10,30),
                cv2.FONT_HERSHEY_SIMPLEX,0.7,(0,255,0),2)

    cv2.putText(img, f"Birds: {bird_count}", (10,60),
                cv2.FONT_HERSHEY_SIMPLEX,0.7,(255,0,0),2)

    # ---------------- SERVER UPDATE ----------------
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
