from processing_video import *


avi_files = find_avi_files(".")

for avi_file in avi_files:

    base_dir = os.path.dirname(avi_file)
    pic_dir = os.path.join(base_dir, "pic")
    compressed_video_dir = os.path.join(base_dir, "compressed")

    os.makedirs(pic_dir, exist_ok=True)
    os.makedirs(os.path.join(pic_dir,os.path.splitext(os.path.basename(avi_file))[0]), exist_ok=True)


    os.makedirs(compressed_video_dir, exist_ok=True)

    compressed_video_path = os.path.join(compressed_video_dir, os.path.splitext(os.path.basename(avi_file))[0] + '.mp4')

    target_brightness = 100

    brightness_multiplier = target_brightness / get_averaged_pixel_data(avi_file, frame_number=0)

    convert_avi(
        avi_file,
        crf=28,
        preset='slow',
        audio_bitrate='96k',
        brightness_multiplier=brightness_multiplier,
        output_filepath=compressed_video_path
    )

    pic_num = 10

    for i in range(pic_num):

        frame_num = i * get_avi_frame_number(avi_file) // pic_num

        extract_frame(
            compressed_video_path,
            frame_number=frame_num,
            output_image=os.path.join(pic_dir, os.path.splitext(os.path.basename(avi_file))[0] + f'/frame_{frame_num}.jpg')
        )