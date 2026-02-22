from PIL import Image


class CompositionAnalyzer:
    def analyze(self, image_path: str) -> dict:
        img = Image.open(image_path)
        width, height = img.size

        aspect_ratio = round(width / height, 2)

        if abs(aspect_ratio - 1.0) < 0.1:
            orientation = "square"
        elif aspect_ratio > 1.0:
            orientation = "landscape"
        else:
            orientation = "portrait"

        return {
            "width": width,
            "height": height,
            "aspect_ratio": aspect_ratio,
            "orientation": orientation,
            "resolution": f"{width}x{height}",
            "megapixels": round(width * height / 1_000_000, 1),
        }
