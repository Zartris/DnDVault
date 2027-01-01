"""Convert top-left image coordinates to the vault's lower-left reference plane."""
import math

def to_reference(point, image_size, reference_extent):
    u,v = point
    width,height = image_size
    x_extent,y_extent = reference_extent
    if not all(math.isfinite(x) and x > 0 for x in (*image_size,*reference_extent)):
        raise ValueError("Image size and reference extent must be finite and positive.")
    if not (0 <= u <= width and 0 <= v <= height):
        raise ValueError("Pixel coordinate outside image extent.")
    return [u*x_extent/width, (height-v)*y_extent/height]

def to_image(point, image_size, reference_extent):
    x,y = point
    width,height = image_size
    x_extent,y_extent = reference_extent
    if not all(math.isfinite(v) and v > 0 for v in (*image_size,*reference_extent)):
        raise ValueError("Image size and reference extent must be finite and positive.")
    if not (0 <= x <= x_extent and 0 <= y <= y_extent):
        raise ValueError("Reference coordinate outside map extent.")
    return [x*width/x_extent, (y_extent-y)*height/y_extent]
