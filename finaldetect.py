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
    if len(faces) == 0 and not fireDetected:

        blob = cv2.dnn.blobFromImage(img, 0.007843, (300,300), 127.5)
        net.setInput(blob)
        detections = net.forward()

        h, w = img.shape[:2]

        for i in range(detections.shape[2]):
            confidence = detections[0,0,i,2]

            if confidence > 0.85:

                classId = int(detections[0,0,i,1])
                label_name = classNames[classId]

                if label_name == "person":
                    continue

                box = detections[0,0,i,3:7] * [w,h,w,h]
                (x1,y1,x2,y2) = box.astype("int")

                area = (x2-x1)*(y2-y1)

                if area < 5000:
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
