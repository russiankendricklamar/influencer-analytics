import numpy as np
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor


class ImageEmbedder:
    def __init__(
        self,
        model_name: str = "openai/clip-vit-base-patch32",
        model: CLIPModel | None = None,
        processor: CLIPProcessor | None = None,
    ) -> None:
        self._model = model or CLIPModel.from_pretrained(model_name)
        self._processor = processor or CLIPProcessor.from_pretrained(model_name)

    def embed(self, image_path: str) -> np.ndarray:
        image = Image.open(image_path).convert("RGB")
        inputs = self._processor(images=image, return_tensors="pt")

        with torch.no_grad():
            embedding = self._model.get_image_features(**inputs)

        return embedding.squeeze().numpy()

    def similarity(self, embedding_a: np.ndarray, embedding_b: np.ndarray) -> float:
        norm_a = embedding_a / np.linalg.norm(embedding_a)
        norm_b = embedding_b / np.linalg.norm(embedding_b)
        return float(np.dot(norm_a, norm_b))
