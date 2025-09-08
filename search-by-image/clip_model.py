from PIL import Image
import torch
from transformers import CLIPProcessor, CLIPModel

class CLIPPredictor:
    def __init__(self):
        # Tải mô hình CLIP
        try:
            self.clip_model = CLIPModel.from_pretrained("openai/clip-vit-base-patch32")
            self.processor = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")
            print("✅ Đã tải mô hình CLIP thành công!")
        except Exception as e:
            print(f"❌ Lỗi tải mô hình CLIP: {e}")
            raise
    
    def compute_similarity(self, input_image_path, candidate_images):
        """Tính độ tương đồng giữa ảnh đầu vào và danh sách ảnh ứng viên"""
        if not candidate_images:
            return []
            
        try:
            input_image = Image.open(input_image_path).convert("RGB")
            images = [input_image] + candidate_images
            
            inputs = self.processor(images=images, return_tensors="pt", padding=True)
            
            with torch.no_grad():
                outputs = self.clip_model.get_image_features(**inputs)
                input_feat = outputs[0:1]
                other_feats = outputs[1:]
                similarity = torch.nn.functional.cosine_similarity(input_feat, other_feats)
            
            return similarity.tolist()
        except Exception as e:
            print(f"⚠️ Lỗi khi tính similarity: {e}")
            return []