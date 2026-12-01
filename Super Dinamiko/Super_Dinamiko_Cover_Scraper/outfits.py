import hashlib
import json
import os
from pathlib import Path
from urllib.request import urlopen

from PIL import Image, ImageOps


MODEL_URL = ("https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/"
             "6b7c523703ae26e39be4b03774966f8571c7f523/onnx/vision_model_quantized.onnx")
MODEL_BYTES = 89_117_001
PROMPTS = {
    "outfit": [
        "an album cover photograph of a music group posing together in their outfits",
        "a full length photograph of a singer wearing visible clothes on an album cover",
        "an album cover portrait of a musician posed from the waist up with clothing plainly visible",
        "a vintage record sleeve with a photograph of a band in matching stage clothes",
        "an album cover photograph of people in distinctive clothing, with upper bodies and outfits visible",
        "a black and white photograph of musicians wearing clothes, standing or sitting together",
    ],
    "portrait": [
        "album cover art with a very tight close up of a face, only the head",
        "a close-up headshot of a singer's face with barely any clothing visible",
        "an album cover with people far in the distance, silhouettes or tiny figures",
        "a cropped album cover portrait showing mostly a face or an isolated head",
    ],
    "illustration": [
        "an illustrated album cover with a drawing or painting of people wearing clothes",
        "a record sleeve with an illustration of a person or a cartoon character",
        "an album cover with a collage and partly obscured human figures",
    ],
    "other": [
        "a record sleeve with only text, a name or stylized lettering and no person",
        "an album cover with a logo, symbol or geometric shapes and no people",
        "an album cover depicting a landscape, architecture or a place with nobody in the image",
        "a plain record center label, vinyl disc or blank record sleeve without people",
        "an album cover featuring objects, an instrument or food with no people",
        "abstract album art without any human figures",
    ],
}


def get_model(directory, checksum):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "clip-vision-int8.onnx"
    if path.is_file() and path.stat().st_size == MODEL_BYTES:
        with path.open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() == checksum:
                return path
    print("Downloading the outfit model (85 MB, first run only).", flush=True)
    temporary = path.with_suffix(".part")
    try:
        # The model is expected to match the pinned checkpoint exactly.
        with urlopen(MODEL_URL, timeout=35) as response, temporary.open("wb") as file:
            total = 0
            next_message = 20_000_000
            while chunk := response.read(1_048_576):
                total += len(chunk)
                if total > MODEL_BYTES:
                    raise ValueError("Outfit model download is larger than expected")
                file.write(chunk)
                if total >= next_message:
                    print(f"  Model download: {total * 100 // MODEL_BYTES}%", flush=True)
                    next_message += 20_000_000
        with temporary.open("rb") as file:
            if total != MODEL_BYTES or hashlib.file_digest(file, "sha256").hexdigest() != checksum:
                raise ValueError("Outfit model download did not match the expected file")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return path


class OutfitRanker:
    def __init__(self, model_directory):
        import numpy as np
        import onnxruntime

        with Path(__file__).with_name("outfit_vectors.json").open(encoding="utf-8") as file:
            vectors = json.load(file)
        path = get_model(model_directory, vectors["vision_sha256"])
        self.groups = []
        for group, rows in vectors["groups"].items():
            self.groups.append((group, np.asarray(rows, dtype=np.float32)))
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = min(4, os.cpu_count() or 1)
        options.inter_op_num_threads = 1
        options.log_severity_level = 3
        self.session = onnxruntime.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])

    def rank(self, image):
        import numpy as np

        # Preserve the whole sleeve, including bodies near the edge of a scan.
        canvas = ImageOps.pad(image, (224, 224), method=Image.Resampling.BICUBIC, color=(123, 117, 104))
        pixels = np.asarray(canvas, dtype=np.float32) / 255
        pixels = (pixels - np.array([.48145466, .4578275, .40821073], np.float32)) / np.array(
            [.26862954, .26130258, .27577711], np.float32)
        pixels = np.ascontiguousarray(pixels.transpose(2, 0, 1)[None, ...])
        feature = self.session.run(["image_embeds"], {"pixel_values": pixels})[0][0]
        feature /= max(float(np.linalg.norm(feature)), 1e-9)
        scores = {}
        for label, vectors in self.groups:
            similarities = np.sort(vectors @ feature)
            scores[label] = float(similarities[-2:].mean())

        outfit_gap = scores["outfit"] - max(scores[key] for key in ("portrait", "illustration", "other"))
        other_gap = scores["other"] - max(scores[key] for key in ("outfit", "portrait", "illustration"))
        if outfit_gap >= .007 and min(image.size) >= 120:
            return "Likely outfits", outfit_gap, "Clothing likely visible in a photo"
        if other_gap >= .015:
            return "Skipped", outfit_gap, "Model strongly favored art, lettering or objects without visible people"
        return "Review", outfit_gap, "Clothing visibility uncertain"
