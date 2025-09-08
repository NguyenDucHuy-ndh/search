import cv2
import numpy as np
from PIL import Image
import os

def crop_main_object(image_path):
    """Xử lý ảnh với các phương pháp phù hợp cho nhiều loại sản phẩm"""
    print("🔍 Đang tiền xử lý ảnh...")
    
    try:
        # Tạo tên file đầu ra
        base_name = os.path.splitext(image_path)[0]
        output_path = f"{base_name}_processed.jpg"
        
        # Đọc ảnh
        img = cv2.imread(image_path)
        if img is None:
            print("⚠️ Không thể đọc ảnh, sử dụng ảnh gốc")
            return image_path
        
        # Lưu kích thước gốc
        original_size = img.shape[:2]
        
        # 1. Thực hiện tăng cường chất lượng ảnh
        # Chuẩn hóa kích thước 
        img_resized = cv2.resize(img, (640, 640))
        
        # Tăng cường độ tương phản
        lab = cv2.cvtColor(img_resized, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        cl = clahe.apply(l)
        enhanced_lab = cv2.merge((cl, a, b))
        img_enhanced = cv2.cvtColor(enhanced_lab, cv2.COLOR_LAB2BGR)
        
        # 2. Phát hiện và cắt đối tượng chính
        # Chuyển sang grayscale
        gray = cv2.cvtColor(img_enhanced, cv2.COLOR_BGR2GRAY)
        
        # Làm mờ để giảm nhiễu
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        
        # Phát hiện cạnh
        edges = cv2.Canny(blurred, 50, 150)
        
        # Thực hiện phép nở để kết nối các cạnh
        dilated = cv2.dilate(edges, None, iterations=2)
        
        # Tìm contour
        contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        # Nếu tìm thấy contour
        if contours:
            # Lọc các contour quá nhỏ
            valid_contours = [cnt for cnt in contours if cv2.contourArea(cnt) > 1000]
            
            if valid_contours:
                # Tìm contour lớn nhất
                main_contour = max(valid_contours, key=cv2.contourArea)
                x, y, w, h = cv2.boundingRect(main_contour)
                
                # Kiểm tra xem contour có đủ lớn không
                if w > img_enhanced.shape[1] * 0.2 and h > img_enhanced.shape[0] * 0.2:
                    # Mở rộng vùng cắt
                    padding_x = int(w * 0.1)
                    padding_y = int(h * 0.1)
                    x1 = max(0, x - padding_x)
                    y1 = max(0, y - padding_y)
                    x2 = min(img_enhanced.shape[1], x + w + padding_x)
                    y2 = min(img_enhanced.shape[0], y + h + padding_y)
                    
                    # Cắt ảnh
                    cropped = img_enhanced[y1:y2, x1:x2]
                    
                    # Kiểm tra kết quả
                    if cropped.size > 0:
                        # Lưu ảnh đã cắt
                        cv2.imwrite(output_path, cropped)
                        print(f"✅ Đã cắt đối tượng chính và lưu tại: {output_path}")
                        return output_path
        
        # Nếu không thể cắt, sử dụng ảnh đã tăng cường
        cv2.imwrite(output_path, img_enhanced)
        print(f"✅ Đã tăng cường chất lượng ảnh và lưu tại: {output_path}")
        return output_path
        
    except Exception as e:
        print(f"⚠️ Lỗi khi xử lý ảnh: {e}")
        return image_path