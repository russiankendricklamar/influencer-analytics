import numpy as np
from PIL import Image
from sklearn.cluster import KMeans


class ColorAnalyzer:
    def __init__(self, n_colors: int = 5) -> None:
        self._n_colors = n_colors

    def analyze(self, image_path: str) -> dict:
        img = Image.open(image_path).convert("RGB")
        img_resized = img.resize((150, 150))
        pixels = np.array(img_resized).reshape(-1, 3).astype(float)

        kmeans = KMeans(n_clusters=self._n_colors, n_init=10, random_state=42)
        kmeans.fit(pixels)

        _, counts = np.unique(kmeans.labels_, return_counts=True)
        total = counts.sum()

        sorted_indices = np.argsort(-counts)
        colors = []
        for idx in sorted_indices:
            center = kmeans.cluster_centers_[idx]
            r, g, b = int(center[0]), int(center[1]), int(center[2])
            colors.append({
                "hex": f"#{r:02x}{g:02x}{b:02x}",
                "rgb": [r, g, b],
                "percentage": round(float(counts[idx]) / total * 100, 1),
            })

        luminance = float(np.mean(pixels @ np.array([0.299, 0.587, 0.114])))

        return {
            "dominant_colors": colors,
            "brightness": round(luminance, 1),
            "is_dark": luminance < 128,
        }
