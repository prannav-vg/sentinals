"""Click to draw zones on a camera frame; prints YAML to paste into config.yaml.

python -m tools.draw_zones --source 0
  left-click : add point      n : finish zone (asks name/type in terminal)
  u          : undo point     q : quit and print YAML
"""
import argparse

import cv2

pts, zones = [], []


def on_click(event, x, y, *_):
    if event == cv2.EVENT_LBUTTONDOWN:
        pts.append((x, y))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="0")
    ap.add_argument("--width", type=int, default=960)
    a = ap.parse_args()
    src = int(a.source) if a.source.isdigit() else a.source
    cap = cv2.VideoCapture(src)
    for _ in range(10):
        ok, frame = cap.read()
    cap.release()
    if not ok:
        raise SystemExit("could not read a frame from source")
    frame = cv2.resize(frame, (a.width, int(frame.shape[0] * a.width / frame.shape[1])))
    h, w = frame.shape[:2]

    cv2.namedWindow("zones")
    cv2.setMouseCallback("zones", on_click)
    while True:
        vis = frame.copy()
        for z in zones:
            p = [(int(x * w), int(y * h)) for x, y in z["polygon"]]
            for i in range(len(p)):
                cv2.line(vis, p[i], p[(i + 1) % len(p)], (0, 0, 255), 2)
        for i, p in enumerate(pts):
            cv2.circle(vis, p, 4, (0, 255, 0), -1)
            if i:
                cv2.line(vis, pts[i - 1], p, (0, 255, 0), 2)
        cv2.imshow("zones", vis)
        k = cv2.waitKey(30) & 0xFF
        if k == ord("u") and pts:
            pts.pop()
        elif k == ord("n") and len(pts) >= 3:
            name = input("zone name: ").strip() or f"zone{len(zones) + 1}"
            ztype = input("type [restricted/watch]: ").strip() or "watch"
            zones.append({"name": name, "type": ztype,
                          "polygon": [[round(x / w, 3), round(y / h, 3)] for x, y in pts]})
            pts.clear()
        elif k == ord("q"):
            break
    cv2.destroyAllWindows()
    print("\nzones:")
    for z in zones:
        print(f"  - name: {z['name']}\n    type: {z['type']}\n    polygon: {z['polygon']}")


if __name__ == "__main__":
    main()
