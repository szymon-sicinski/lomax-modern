**No more frame drops at the bridges with upscaled sprites.** Each step of a crossing scaled hundreds
of tiles again, falling rocks were turned pixel by pixel, and Python's garbage collector paused the
picture for up to 90 ms. The planes are now ready-made bitmaps, the rocks are kept, and the
collector runs only while a level loads. The picture is unchanged.
