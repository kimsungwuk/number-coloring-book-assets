
import cv2
import numpy as np
import os

def hex_to_rgb(hex_color):
    hex_color = hex_color.lstrip('#')
    return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))

def rgb_to_hex(rgb):
    return '#{:02x}{:02x}{:02x}'.format(int(rgb[0]), int(rgb[1]), int(rgb[2]))

def image_to_vectors_cv(image_path, output_path, n_colors=24):
    # 1. Read Image
    img = cv2.imread(image_path)
    if img is None:
        print(f"Failed to load {image_path}")
        return

    # 2. Pre-processing: Blur to remove noise but keep edges
    # Bilateral Filter is perfect for "Cartoon" look
    img = cv2.bilateralFilter(img, d=9, sigmaColor=75, sigmaSpace=75)
    
    # Resize for processing (High resolution creates too many tiny fragments)
    # A width of around 800 is good for quality
    height, width = img.shape[:2]
    max_dim = 600
    scale = max_dim / max(width, height)
    new_w, new_h = int(width * scale), int(height * scale)
    img_small = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)

    # 3. K-Means Clustering (Quantization)
    data = img_small.reshape((-1, 3))
    data = np.float32(data)
    
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 10, 1.0)
    # n_colors determines complexity
    ret, label, center = cv2.kmeans(data, n_colors, None, criteria, 10, cv2.KMEANS_RANDOM_CENTERS)
    
    center = np.uint8(center)
    res = center[label.flatten()]
    result_img = res.reshape((img_small.shape))
    
    # Reshape label to 2D for border analysis
    label2d = label.reshape((new_h, new_w))
    
    # 4. Extract Contours for each color
    svg_content = f'<svg viewBox="0 0 {new_w} {new_h}" xmlns="http://www.w3.org/2000/svg">\n'
    
    # Background Identification Strategy:
    # 1. Look at the borders of the image to find the true background color index.
    # 2. Even if an inner object has the same color, we should keep it.
    
    # Check borders for most frequent label
    border_labels = []
    border_labels.extend(label2d[0, :])           # Top row
    border_labels.extend(label2d[new_h-1, :])     # Bottom row
    border_labels.extend(label2d[:, 0])           # Left col
    border_labels.extend(label2d[:, new_w-1])     # Right col
    
    unique_border, counts_border = np.unique(border_labels, return_counts=True)
    bg_label = unique_border[np.argmax(counts_border)]
    
    # Always draw white background base
    svg_content += f'  <rect width="{new_w}" height="{new_h}" fill="#FFFFFF" />\n'

    min_area = 20 # Minimum area to be considered a shape
    
    for i in range(n_colors):
        # Create mask for this color
        mask = cv2.inRange(result_img, center[i], center[i])
        
        # Morphological opening
        kernel = np.ones((3,3), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
        
        # Find contours
        contours, hierarchy = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        color_hex = rgb_to_hex(center[i][::-1])
        
        for cnt in contours:
            if cv2.contourArea(cnt) < min_area:
                continue
            
            # If this is the background color, check if it touches the edges
            if i == bg_label:
                x, y, w, h = cv2.boundingRect(cnt)
                # Check if touching edges (with small tolerance)
                touching_edge = (x <= 2) or (y <= 2) or (x + w >= new_w - 2) or (y + h >= new_h - 2)
                
                if touching_edge:
                    continue # This IS the background, let it be white (from rect)
                
                # Else: It's an internal hole/object of the same color as background -> Draw it!
                
            # Simplify contour
            epsilon = 0.001 * cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, epsilon, True)
            
            if len(approx) < 3: continue
            
            points = approx.reshape(-1, 2)
            d_str = "M " + " L ".join([f"{p[0]} {p[1]}" for p in points]) + " Z"
            
            svg_content += f'  <path d="{d_str}" fill="{color_hex}" stroke="black" stroke-width="0.5" stroke-linejoin="round"/>\n'

    svg_content += '</svg>'
    
    with open(output_path, 'w') as f:
        f.write(svg_content)
    print(f"Created OpenCV Vector: {output_path}")

def main():
    source_dir = 'assets/images'
    target_dir = 'assets/coloring_pages'
    
    if not os.path.exists(source_dir): return

    processed_count = 0
    for filename in os.listdir(source_dir):
        if filename.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
            input_path = os.path.join(source_dir, filename)
            
            name_without_ext = os.path.splitext(filename)[0]
            clean_name = ''.join(c if c.isalnum() else '_' for c in name_without_ext)
            output_filename = f'converted_{clean_name}.svg'
            output_path = os.path.join(target_dir, output_filename)
            
            # 32 colors gives a good Happy Color complexity
            image_to_vectors_cv(input_path, output_path, n_colors=32)
            processed_count += 1
            
    print(f"Done! Processed {processed_count} images using OpenCV.")

if __name__ == '__main__':
    main()
