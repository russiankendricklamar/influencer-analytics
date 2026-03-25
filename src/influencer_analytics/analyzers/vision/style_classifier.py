import structlog
import torch
from PIL import Image
from transformers import CLIPModel, CLIPProcessor

logger = structlog.get_logger()

STYLE_LABELS = [
    "portrait photo",
    "lifestyle photo",
    "product photo",
    "outdoor nature photo",
    "urban street photo",
    "studio photo",
    "selfie",
    "group photo",
    "food photo",
    "fashion photo",
    "fitness workout photo",
    "travel photo",
    "artistic creative photo",
    "behind the scenes photo",
    "promotional advertisement",
]


class StyleClassifier:
    def __init__(
        self,
        model_name: str = "openai/clip-vit-base-patch32",
        model: CLIPModel | None = None,
        processor: CLIPProcessor | None = None,
    ) -> None:
        self._model = model or CLIPModel.from_pretrained(model_name)
        self._processor = processor or CLIPProcessor.from_pretrained(model_name)

    def classify(self, image_path: str) -> dict:
        image = Image.open(image_path).convert("RGB")
        inputs = self._processor(
            text=STYLE_LABELS,
            images=image,
            return_tensors="pt",
            padding=True,
        )

        with torch.no_grad():
            outputs = self._model(**inputs)
            logits = outputs.logits_per_image
            probs = logits.softmax(dim=1).squeeze()

        results = {
            label: round(prob.item(), 4)
            for label, prob in zip(STYLE_LABELS, probs)
        }

        top_style = max(results, key=lambda k: results[k])

        return {
            "visual_style": top_style,
            "style_confidence": results[top_style],
            "style_scores": dict(
                sorted(results.items(), key=lambda x: -x[1])[:5]
            ),
        }
