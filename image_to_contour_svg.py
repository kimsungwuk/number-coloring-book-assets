
import os
import math
import sys
from PIL import Image, ImageFilter

# Increase recursion depth for complex tracings
sys.setrecursionlimit(20000)

# -----------------------------------------------------------------------------
# High-Fidelity Vectorization (Preserving Shape & Detail)
# -----------------------------------------------------------------------------

def quantize_image(img, n_colors=32):
    """
    Reduces colors but preserves edges better.
    Uses a smaller filter radius to keep details.
    """
    rgb_img = img.convert('RGB')
    # Filter size 3 is much sharper than 5
    smooth_img = rgb_img.filter(ImageFilter.MedianFilter(size=3))
    # method=2 (FastOctree) is good
    quantized = smooth_img.quantize(colors=n_colors, method=2)
    return quantized

def perpendicular_distance(point, start, end):
    if start == end:
        return math.sqrt((point[0]-start[0])**2 + (point[1]-start[1])**2)
    n = abs((end[1] - start[1]) * point[0] - (end[0] - start[0]) * point[1] + end[0] * start[1] - end[1] * start[0])
    d = math.sqrt((end[1] - start[1])**2 + (end[0] - start[0])**2)
    return n / d

def ramer_douglas_peucker(points, epsilon):
    """Simplifies points."""
    if len(points) < 3: return points
    dmax = 0
    index = 0
    end = len(points) - 1
    for i in range(1, end):
        d = perpendicular_distance(points[i], points[0], points[end])
        if d > dmax:
            index = i
            dmax = d
    if dmax > epsilon:
        rec1 = ramer_douglas_peucker(points[:index+1], epsilon)
        rec2 = ramer_douglas_peucker(points[index:], epsilon)
        return rec1[:-1] + rec2
    else:
        return [points[0], points[end]]

def chaikin_smooth(points, iterations=1):
    """
    Slight smoothing only.
    """
    if len(points) < 3: return points
    closed = (points[0] == points[-1])
    
    current_points = points
    for _ in range(iterations):
        new_points = []
        for i in range(len(current_points) - 1):
            p0 = current_points[i]
            p1 = current_points[i+1]
            
            # Use 10% cut instead of 25% to preserve corners better
            # Q = 0.90*p0 + 0.10*p1
            # R = 0.10*p0 + 0.90*p1
            
            factor = 0.15 # Less smoothing (closer to original shape)
            
            qx = (1-factor) * p0[0] + factor * p1[0]
            qy = (1-factor) * p0[1] + factor * p1[1]
            
            rx = factor * p0[0] + (1-factor) * p1[0]
            ry = factor * p0[1] + (1-factor) * p1[1]
            
            new_points.append((qx, qy))
            new_points.append((rx, ry))
        
        if closed: new_points.append(new_points[0])
        current_points = new_points
    return current_points

def trace_contour(pixels, width, height, visited, start_x, start_y, color_idx):
    dirs = [(0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)]
    contour = []
    
    curr_x, curr_y = start_x, start_y
    contour.append((curr_x, curr_y))
    
    check_dir_idx = 6 
    max_steps = width * height * 2 
    steps = 0
    start_pos = (start_x, start_y)
    
    while steps < max_steps:
        found_next = False
        for i in range(8):
            idx = (check_dir_idx + i) % 8
            dx, dy = dirs[idx]
            nx, ny = curr_x + dx, curr_y + dy
            
            if 0 <= nx < width and 0 <= ny < height:
                if pixels[ny * width + nx] == color_idx:
                    curr_x, curr_y = nx, ny
                    contour.append((curr_x, curr_y))
                    check_dir_idx = (idx + 5) % 8
                    found_next = True
                    break
        if not found_next: break
        # Strict closure check: must be > 3 points to close
        if (curr_x, curr_y) == start_pos and len(contour) > 2: 
            break
        steps += 1
        
    return contour

def image_to_vectors(image_path, output_path, n_colors=32):
    try:
        raw_img = Image.open(image_path)
    except Exception as e:
        print(f"Error: {e}")
        return

    # Use HIGHER resolution for details
    target_width = 360 # 3x bigger than before
    aspect = raw_img.height / raw_img.width
    target_height = int(target_width * aspect)
    
    img = raw_img.resize((target_width, target_height), Image.Resampling.LANCZOS)
    q_img = quantize_image(img, n_colors)
    palette = q_img.getpalette()
    pixels = list(q_img.getdata())
    width, height = q_img.size
    
    visited_global = [False] * (width * height)
    svg_paths = []
    
    # Background color guess
    counts = {}
    for p in pixels: counts[p] = counts.get(p, 0) + 1
    bg_color_idx = max(counts, key=counts.get)
    
    print(f"Vectorizing {image_path} (High Quality)...")
    
    for y in range(height):
        for x in range(width):
            idx = y * width + x
            if not visited_global[idx]:
                color_idx = pixels[idx]
                
                # We need to ensure we are on the edge or start of a region
                # With quantization, scanning order usually hits top-left of a blob first.
                
                visited_global[idx] = True
                
                # Check neighbors to see if it's worth tracing (simple noise filter)
                # Or just trace and check length
                raw_path = trace_contour(pixels, width, height, visited_global, x, y, color_idx)
                
                # Retroactive flood fill to mark internal pixels as processed
                # This prevents re-tracing insides
                fill_stack = [(x,y)]
                blob_size = 0
                
                # Use a separate set for fill to avoid re-visiting
                while fill_stack:
                    fx, fy = fill_stack.pop()
                    blob_size += 1
                    for dx, dy in [(0,1), (0,-1), (1,0), (-1,0)]:
                        nx, ny = fx + dx, fy + dy
                        if 0 <= nx < width and 0 <= ny < height:
                            nidx = ny * width + nx
                            if not visited_global[nidx] and pixels[nidx] == color_idx:
                                visited_global[nidx] = True
                                fill_stack.append((nx, ny))
                
                # Keep smaller details (threshold 5 instead of 15)
                if blob_size < 5: 
                    continue
                
                if len(raw_path) < 3:
                    continue

                # 1. Simplify LIGHTLY (Preserve shape)
                # Epsilon 0.8 is very detailed (was 1.8)
                simple_path = ramer_douglas_peucker(raw_path, epsilon=0.8)
                
                # 2. Smooth LIGHTLY (Just remove jaggedness)
                # 1 iteration, low factor
                smooth_path_points = chaikin_smooth(simple_path, iterations=1)

                r = palette[color_idx * 3]
                g = palette[color_idx * 3 + 1]
                b = palette[color_idx * 3 + 2]
                hex_color = f'#{r:02x}{g:02x}{b:02x}'
                
                d_str = "M " + " L ".join([f"{p[0]:.1f} {p[1]:.1f}" for p in smooth_path_points]) + " Z"
                svg_paths.append((d_str, hex_color))

    svg_content = f'<svg viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg">\n'
    
    # Background
    br = palette[bg_color_idx * 3]
    bg = palette[bg_color_idx * 3 + 1]
    bb = palette[bg_color_idx * 3 + 2]
    bg_hex = f'#{br:02x}{bg:02x}{bb:02x}'
    svg_content += f'  <rect width="{width}" height="{height}" fill="{bg_hex}" />\n'
    
    for d, color in svg_paths:
        # Thin, sharp lines
        svg_content += f'  <path d="{d}" fill="{color}" stroke="black" stroke-width="0.3" stroke-linejoin="round"/>\n'
        
    svg_content += '</svg>'
    
    with open(output_path, 'w') as f:
        f.write(svg_content)
    print(f"Created HQ Vector: {output_path} ({len(svg_paths)} shapes)")

def main():
    source_dir = 'assets/images'
    target_dir = 'assets/coloring_pages'
    if not os.path.exists(source_dir): return
    for filename in os.listdir(source_dir):
        if filename.lower().endswith(('.png', '.jpg', '.jpeg')):
            name_without_ext = os.path.splitext(filename)[0]
            clean_name = ''.join(c if c.isalnum() else '_' for c in name_without_ext)
            output_filename = f'converted_{clean_name}.svg'
            
            image_to_vectors(
                os.path.join(source_dir, filename), 
                os.path.join(target_dir, output_filename),
                n_colors=24 # Increase colors for fidelity
            )
if __name__ == '__main__':
    main()
