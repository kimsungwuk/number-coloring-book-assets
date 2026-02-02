
import os
import math
from PIL import Image, ImageFilter

def get_pixel_intensity(img, x, y):
    # Safe pixel access
    x = max(0, min(img.width - 1, int(x)))
    y = max(0, min(img.height - 1, int(y)))
    r, g, b = img.getpixel((x, y))
    return (r + g + b) / 3.0

def find_strongest_edge_nearby(img, cx, cy, radius=8):
    # Look around (cx, cy) to find a pixel with high contrast (edge)
    # Simple gradient magnitude
    best_x, best_y = cx, cy
    max_grad = 0
    
    w, h = img.size
    
    # Scan area
    start_x = max(1, int(cx - radius))
    end_x = min(w - 2, int(cx + radius))
    start_y = max(1, int(cy - radius))
    end_y = min(h - 2, int(cy + radius))
    
    for y in range(start_y, end_y, 2): # Step 2 for speed
        for x in range(start_x, end_x, 2):
            # Simple Sobel-ish
            # Gx
            p_left = get_pixel_intensity(img, x-1, y)
            p_right = get_pixel_intensity(img, x+1, y)
            gx = p_right - p_left
            
            # Gy
            p_up = get_pixel_intensity(img, x, y-1)
            p_down = get_pixel_intensity(img, x, y+1)
            gy = p_down - p_up
            
            magnitude = abs(gx) + abs(gy)
            
            # Distance weighting (prefer closer edges)
            dist = math.sqrt((x-cx)**2 + (y-cy)**2)
            if dist > 0:
                score = magnitude / (dist * 0.5 + 1)
            else:
                score = magnitude
                
            if score > max_grad:
                max_grad = score
                best_x, best_y = x, y
                
    # Only move if edge is strong enough
    if max_grad > 30:
        return best_x, best_y
    return cx, cy

def create_deformed_grid_svg(image_path, output_path, cols=25):
    try:
        img = Image.open(image_path).convert('RGB')
    except Exception as e:
        print(f"Failed to open {image_path}: {e}")
        return

    width, height = img.size
    aspect_ratio = height / width
    rows = int(cols * aspect_ratio)
    
    cell_w = width / cols
    cell_h = height / rows

    # 1. Create initial grid points
    grid = []
    for r in range(rows + 1):
        row_points = []
        for c in range(cols + 1):
            x = c * cell_w
            y = r * cell_h
            row_points.append([x, y]) # Mutable list
        grid.append(row_points)
        
    # 2. Deform grid points towards edges (Snapping)
    # We don't move boundary points to keep the frame rectangle
    for r in range(1, rows):
        for c in range(1, cols):
            ox, oy = grid[r][c]
            nx, ny = find_strongest_edge_nearby(img, ox, oy, radius=min(cell_w, cell_h) * 0.8)
            
            # Ease towards the edge (not full snap to avoid tangled mesh)
            grid[r][c][0] = ox * 0.3 + nx * 0.7
            grid[r][c][1] = oy * 0.3 + ny * 0.7

    svg_content = f'<svg viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">\n'

    # 3. Create Polygons (Quads) from deformed grid
    for r in range(rows):
        for c in range(cols):
            p1 = grid[r][c]
            p2 = grid[r][c+1]
            p3 = grid[r+1][c+1]
            p4 = grid[r+1][c]
            
            # Calculate centroid for color sampling
            cx = int((p1[0] + p2[0] + p3[0] + p4[0]) / 4)
            cy = int((p1[1] + p2[1] + p3[1] + p4[1]) / 4)
            cx = max(0, min(width-1, cx))
            cy = max(0, min(height-1, cy))
            
            pixel = img.getpixel((cx, cy))
            hex_color = f'#{pixel[0]:02x}{pixel[1]:02x}{pixel[2]:02x}'
            
            path = f'M {p1[0]:.2f} {p1[1]:.2f} L {p2[0]:.2f} {p2[1]:.2f} L {p3[0]:.2f} {p3[1]:.2f} L {p4[0]:.2f} {p4[1]:.2f} Z'
            svg_content += f'  <path d="{path}" fill="{hex_color}" stroke="black" stroke-width="0.6"/>\n'

    svg_content += '</svg>'
    
    with open(output_path, 'w') as f:
        f.write(svg_content)
    print(f"Created Deformed Grid Mosaic: {output_path}")

def main():
    source_dir = 'assets/images'
    target_dir = 'assets/coloring_pages'
    
    if not os.path.exists(source_dir):
        return

    processed_count = 0
    for filename in os.listdir(source_dir):
        if filename.lower().endswith(('.png', '.jpg', '.jpeg')):
            name_without_ext = os.path.splitext(filename)[0]
            clean_name = ''.join(c if c.isalnum() else '_' for c in name_without_ext)
            
            output_filename = f'converted_{clean_name}.svg'
            input_path = os.path.join(source_dir, filename)
            output_path = os.path.join(target_dir, output_filename)
            
            # Using 30 columns for a good balance of detail and shape
            create_deformed_grid_svg(input_path, output_path, cols=30)
            processed_count += 1
            
    print(f"Done! Processed {processed_count} images with Deformed Grid style.")

if __name__ == '__main__':
    main()
