import ffmpeg
import os
import subprocess

def convert_avi(filepath, crf=23, preset='medium',  audio_bitrate='128k',brightness_multiplier=1.0, brightness_offset=0.0, output_filepath=None):
    """
    AVI -> MP4 変換 + 圧縮（QuickTime 互換オプションあり）
    追加パラメータ:
    - brightness_multiplier: 各色成分に掛ける倍率（例 1.2 で 20% 明るく）
    - brightness_offset: 各色成分に加算するオフセット（0..255 の範囲想定）
    - normalize_brightness: True のとき histeq() を試みる（利用可能なら）
    """
    if not filepath.lower().endswith('.avi'):
        raise ValueError("Input file must be an AVI file.")

    if output_filepath is None:
        output_filepath = os.path.splitext(filepath)[0] + '.mp4'

    stream = ffmpeg.input(filepath)

    # 明るさ調整（倍率またはオフセットがデフォルトと異なる場合）
    if (brightness_multiplier is not None and float(brightness_multiplier) != 1.0) or (brightness_offset is not None and float(brightness_offset) != 0.0):
        mul = float(brightness_multiplier)
        off = float(brightness_offset)
        # RGB に変換してから lutrgb で各成分を変換（clip で 0..255 に制限）
        stream = stream.filter_('format', 'rgb24')
        r_expr = f"clip(val*{mul}+{off},0,255)"
        g_expr = f"clip(val*{mul}+{off},0,255)"
        b_expr = f"clip(val*{mul}+{off},0,255)"
        stream = stream.filter_('lutrgb', r=r_expr, g=g_expr, b=b_expr)

    output_kwargs = {
        'vcodec': 'libx264',
        'preset': preset,
        'crf': str(crf),
        'acodec': 'aac',
    }

    # output_filepath が決まった後（既存の output_kwargs 構築済みの直前）
    ext = os.path.splitext(output_filepath)[1].lower()

    # QuickTime/MP4 専用オプションは拡張子が .mp4 のときのみ付ける
    if ext == '.mp4':
        output_kwargs.update({
            'pix_fmt': 'yuv420p',
            'movflags': '+faststart',
            'ar': '48000',
            'ac': '2',
        })
    elif ext == '.avi':
        # AVI コンテナ向けに安全なデフォルトに調整
        # - AVI に AAC を入れると一部プレイヤで再生できないことがあるためPCMにする例
        output_kwargs.update({
            # 可逆または互換性優先なら ffv1 / pcm_s16le などを使う
            'acodec': 'pcm_s16le',
            # 必要なら codec を変える（例: libx264 をそのまま使うことも可能）
            # 'vcodec': 'mpeg4',
        })
    else:
        # それ以外の拡張子はそのまま（必要なら追加ケースを追加）
        pass


    (
        stream
        .output(output_filepath, **output_kwargs)
        .run(overwrite_output=True)
    )

    return output_filepath


def extract_frame(filepath, time=None, frame_number=None, output_image='frame.jpg', image_format='jpg', quality=2):
    """
    動画からフレームを抽出
    - time: 'HH:MM:SS' 形式の時間指定
    - frame_number: フレーム番号指定 (0始まり)
    - output_image: 出力画像ファイル名
    """
    if time is not None:
        stream = ffmpeg.input(filepath, ss=time)
    elif frame_number is not None:
        #TODO ここの処理を直す
        stream = ffmpeg.input(filepath)
        # select の式のエスケープを修正（不要なバックスラッシュを削除）
        stream = stream.filter('select', f'eq(n,{frame_number})')
    else:
        raise ValueError("Either time or frame_number must be specified.")

    # Paletted/raw 入力に対する色変換（真っ暗になる問題対策）
    # PNG/JPEG に出す場合は rgb24 に変換しておくと安全
    stream = stream.filter('format', 'rgb24')

    output_kwargs = {
        'vframes': 1,
        # select を使う場合のフレーム重複対策
        'vsync': 0,
    }

    if image_format.lower() in ('jpg','jpeg'):
        output_kwargs['q:v'] = quality  # JPEG 品質設定 (1-31, 小さいほど高品質)

    (
        stream
        .output(output_image, **output_kwargs)
        .run(overwrite_output=True)
    )

    return output_image


def get_averaged_pixel_data(filename,frame_number=0):

    probe = ffmpeg.probe(filename)
    v = next((stream for stream in probe['streams'] if stream['codec_type'] == 'video'), None)

    if not v:
        raise ValueError("No video stream found")
    width, height = int(v['width']), int(v['height'])

    pixel_format = 'gray'

    cmd = ['ffmpeg', '-v', 'error', '-i', filename]

    # select のカンマはフィルタ列の区切りと被るためエスケープ（\\,）しておく
    vf_parts = []
    vf_parts.append(f'select=eq(n\,{frame_number})')
    vf_parts.append(f"format={pixel_format}")

    cmd += ['-vf', ','.join(vf_parts), '-vsync', '0', '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', pixel_format, '-']

    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg error: {proc.stderr.decode('utf-8')}")

    data = proc.stdout

    bytes_per_pixel = 1 if pixel_format.startswith('gray') else 3

    summmed_pixel_data = 0
    for width_index in range(width):
        for height_index in range(height):
            idx = (height_index * width + width_index) * bytes_per_pixel
            summmed_pixel_data+=int(data[idx])

    return summmed_pixel_data/(width*height)
    

def get_avi_frame_number(filepath):
    """
    AVI ファイルの総フレーム数を取得
    """
    probe = ffmpeg.probe(filepath)
    v = next((stream for stream in probe['streams'] if stream['codec_type'] == 'video'), None)

    if not v:
        raise ValueError("No video stream found")

    if 'nb_frames' in v:
        return int(v['nb_frames'])
    else:
        # nb_frames がない場合、duration と r_frame_rate から計算
        duration = float(v['duration'])
        r_frame_rate = v['r_frame_rate']
        num, den = map(int, r_frame_rate.split('/'))
        frame_rate = num / den
        return int(duration * frame_rate)


def find_avi_files(directory = "."):

    """
    指定ディレクトリ内のすべての AVI ファイルを再帰的に検索してリストで返す
    """
    avi_files = []
    for root, dirs, files in os.walk(directory):
        for file in files:
            if file.lower().endswith('.avi'):
                avi_files.append(os.path.join(root, file))
    return avi_files



if __name__ == '__main__':


    #out = convert_avi('GVO80N1171S0.03.avi', crf=28, preset='slow', audio_bitrate='96k', brightness_multiplier=5,output_filepath='output-5.mp4')
    #print('Output:', out)

    #frame_img = extract_frame(
        #'GVO80N1171S0.03.avi',
        #frame_number=150,
        #output_image='extracted_frame.jpg'
    #)

    #for i in range(1000):
        #print('Frame number:', i)
        #get_averaged_pixel_data('GVO80N1171S0.03.avi', frame_number=i)

    #adjust_brightness('GVO80N1171S0.03.avi', 1.2)

    #out = convert_avi('GVO80N1171S0.03.avi', crf=1,brightness_multiplier=5,audio_bitrate='96k',output_filepath='output-5.mp4',preset='placebo')

    print(find_avi_files('.'))

    print(get_avi_frame_number('GVO80N1171S0.03.avi'))


    print(get_averaged_pixel_data('GVO80N1171S0.03.avi', frame_number=0))
    print(get_averaged_pixel_data('compressed/GVO80N1171S0.03.mp4', frame_number=0))
    print(get_averaged_pixel_data('output-5.mp4', frame_number=0))
    print(get_averaged_pixel_data('compressed/output-5.mp4', frame_number=150))