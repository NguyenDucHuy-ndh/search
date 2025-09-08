from PIL import Image
from transformers import BlipProcessor, BlipForConditionalGeneration
import torch

class BLIP2Captioner:
    def __init__(self, device="cuda" if torch.cuda.is_available() else "cpu"):
        print("🔄 Đang tải mô hình BLIP1...")
        self.device = device
        self.processor = BlipProcessor.from_pretrained("Salesforce/blip-image-captioning-base")
        self.model = BlipForConditionalGeneration.from_pretrained("Salesforce/blip-image-captioning-base").to(self.device)
        print("✅ Đã tải xong BLIP1!")

    def generate_caption(self, image_path):
        image = Image.open(image_path).convert("RGB")
        inputs = self.processor(images=image, return_tensors="pt").to(self.device)
        out = self.model.generate(**inputs, max_new_tokens=50)
        caption = self.processor.decode(out[0], skip_special_tokens=True)
        return caption.strip()