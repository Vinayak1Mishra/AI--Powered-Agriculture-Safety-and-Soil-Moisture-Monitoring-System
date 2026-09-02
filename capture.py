import cv2
import os

cam = cv2.VideoCapture(0)
face_detector = cv2.CascadeClassifier('haarcascade_frontalface_default.xml')

count = 0
save_path = "dataset/vinayak"

os.makedirs(save_path, exist_ok=True)

print("?? Press 's' to capture")
print("? Press ESC to exit")

while True:
    ret, img = cam.read()
    if not ret:
        continue

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    faces = face_detector.detectMultiScale(gray, 1.3, 5)

    for (x,y,w,h) in faces:
        cv2.rectangle(img,(x,y),(x+w,y+h),(0,255,0),2)

    cv2.imshow("Capture", img)

    key = cv2.waitKey(1)

    if key == ord('s'):
        for (x,y,w,h) in faces:
            count += 1
            face = img[y:y+h, x:x+w]   # ? COLOR
            cv2.imwrite(f"{save_path}/img_{count}.jpg", face)
            print("Saved:", count)

    elif key == 27:
        break

cam.release()
cv2.destroyAllWindows()
