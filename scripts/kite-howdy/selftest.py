#!/usr/bin/python3
"""Is the library that was just built able to do what Howdy asks of it?

  selftest.py DIST_PACKAGES MODELS_DIR PICTURE

Loads the built dlib from DIST_PACKAGES (not the system's), the three
recognition models from MODELS_DIR, and runs Howdy's own steps on PICTURE
(compare.py: find the faces, find the eyes and nose, turn each face into 128
numbers). scripts/build-howdy.sh runs it before it makes the package, so a
build that cannot recognise a face never reaches an ISO; no camera is needed.
Prints one line and exits 0 when all is well.
"""
import os
import sys


def main(dist, models, picture):
    sys.path.insert(0, dist)
    import dlib
    if not os.path.realpath(dlib.__file__).startswith(os.path.realpath(dist) + os.sep):
        print("selftest: the library came from %s, not from the build" % dlib.__file__)
        return 1
    image = dlib.load_rgb_image(picture)
    detector = dlib.get_frontal_face_detector()
    pose = dlib.shape_predictor(os.path.join(models, "shape_predictor_5_face_landmarks.dat"))
    encoder = dlib.face_recognition_model_v1(os.path.join(models, "dlib_face_recognition_resnet_model_v1.dat"))
    # the detector Howdy uses with "use_cnn = true": it only has to load
    dlib.cnn_face_detection_model_v1(os.path.join(models, "mmod_human_face_detector.dat"))
    faces = detector(image, 1)
    if len(faces) < 2:
        print("selftest: %d faces found in %s, at least 2 expected" % (len(faces), picture))
        return 1
    codes = [encoder.compute_face_descriptor(image, pose(image, face), 1) for face in faces]
    if any(len(code) != 128 for code in codes):
        print("selftest: a face did not become 128 numbers")
        return 1

    def apart(a, b):
        return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5
    again = encoder.compute_face_descriptor(image, pose(image, faces[0]), 1)
    if apart(codes[0], again) > 0.01:
        print("selftest: the same face gave two different answers")
        return 1
    if apart(codes[0], codes[1]) < 0.1:
        print("selftest: two different faces gave the same answer")
        return 1
    print("selftest: dlib %s, %d faces, 128 numbers each, two faces %.2f apart"
          % (dlib.__version__, len(faces), apart(codes[0], codes[1])))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        sys.exit(2)
    sys.exit(main(*sys.argv[1:]))
