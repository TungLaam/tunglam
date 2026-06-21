import gradio as gr
import requests
import json
import wave
import io
import random
import os
import zipfile
import time
import re

# =====================================================================
# 1. Các hàm hỗ trợ xử lý
# =====================================================================
VOICES = {
    "Zundamon (Ngọt ngào)": 3,
    "Shikoku Metan (Bình thường)": 2,
    "Kasane Teto (Bình thường)": 73,
    "Aoyama Ryusei (Giọng Nam - ID 13)": 13
}

def format_srt_time(seconds):
    total_ms = int(round(seconds * 1000))
    hours = total_ms // 3600000
    total_ms %= 3600000
    minutes = total_ms // 60000
    total_ms %= 60000
    secs = total_ms // 1000
    millis = total_ms % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

def xu_ly_va_doc(van_ban_nhap, ten_giong_doc, toc_do, gap_min_ms, gap_max_ms, xoa_cham_cb, progress=gr.Progress()):
    if not van_ban_nhap.strip():
        yield "Vui lòng nhập chữ để đọc!", gr.update(), gr.update()
        return

    danh_sach_cau = [cau.strip() for cau in van_ban_nhap.split('\n') if cau.strip()]
    
    if xoa_cham_cb:
        new_danh_sach = []
        for cau in danh_sach_cau:
            cau_da_xoa = re.sub(r'[。\.]+(["\'」』)\]}]*)$', r'\1', cau)
            new_danh_sach.append(cau_da_xoa)
        danh_sach_cau = new_danh_sach

    speaker_id = VOICES[ten_giong_doc]
    voicevox_url = "http://localhost::50021"
    session = requests.Session()

    try:
        tong_so_cau = len(danh_sach_cau)
        
        temp_dir = "Thu_Muc_Voicevox_Tam"
        os.makedirs(temp_dir, exist_ok=True)
        
        master_raw_frames = []
        srt_blocks = []
        individual_files = []
        total_frames_accumulated = 0 
        
        sample_rate = 24000
        channels = 1
        sampwidth = 2

        progress(0, desc="⏳ Đang khởi động hệ thống...")
        # SỬ DỤNG gr.update() ĐỂ CHỐNG CHỚP NHÁY MÀN HÌNH
        yield f"⏳ Bắt đầu xử lý tổng cộng {tong_so_cau} dòng...", gr.update(), gr.update()

        for i, cau in enumerate(danh_sach_cau):
            progress((i + 1) / tong_so_cau, desc=f"🔄 Đang đọc dòng {i + 1}/{tong_so_cau}")
            
            # Chỉ cập nhật ô Text, giữ nguyên ô Audio và ô File
            yield f"🔄 Đang tạo âm thanh dòng {i + 1}/{tong_so_cau}...\n👉 {cau}", gr.update(), gr.update()
            
            query_payload = {"text": cau, "speaker": speaker_id}
            query_res = session.post(f"{voicevox_url}/audio_query", params=query_payload, timeout=60)
            query_res.raise_for_status()

            query_data = query_res.json()
            query_data["speedScale"] = toc_do

            synth_payload = {"speaker": speaker_id}
            synth_res = session.post(
                f"{voicevox_url}/synthesis",
                params=synth_payload,
                data=json.dumps(query_data),
                headers={"Content-Type": "application/json"},
                timeout=120
            )
            synth_res.raise_for_status()
            
            with wave.open(io.BytesIO(synth_res.content), 'rb') as w:
                voice_frames_count = w.getnframes()
                sample_rate = w.getframerate()
                channels = w.getnchannels()
                sampwidth = w.getsampwidth()
                raw_voice_frames = w.readframes(voice_frames_count)
                
            silence_bytes = b''
            silence_frames_count = 0
            if i < tong_so_cau - 1:
                gap_ms = random.uniform(gap_min_ms, gap_max_ms)
                silence_frames_count = int(round(sample_rate * gap_ms / 1000.0))
                silence_bytes = b'\x00' * silence_frames_count * channels * sampwidth
                
            segment_path = os.path.join(temp_dir, f"Doan_{i+1:03d}.wav")
            with wave.open(segment_path, 'wb') as seg_wav:
                seg_wav.setnchannels(channels)
                seg_wav.setsampwidth(sampwidth)
                seg_wav.setframerate(sample_rate)
                seg_wav.writeframes(raw_voice_frames + silence_bytes)
            individual_files.append(segment_path)

            start_sec = total_frames_accumulated / float(sample_rate)
            end_sec = (total_frames_accumulated + voice_frames_count + silence_frames_count) / float(sample_rate)
            
            start_srt = format_srt_time(start_sec)
            end_srt = format_srt_time(end_sec)
            srt_blocks.append(f"{i+1}\n{start_srt} --> {end_srt}\n{cau}\n")
            
            master_raw_frames.append(raw_voice_frames + silence_bytes)
            total_frames_accumulated += (voice_frames_count + silence_frames_count)
            
            time.sleep(0.1)

        progress(0.95, desc="📦 Đang nén file ZIP...")
        yield "📦 Đang đóng gói Audio và nén file ZIP...", gr.update(), gr.update()
        
        audio_path = os.path.join(temp_dir, "PHU_DE_AUDIO_TONG.wav")
        with wave.open(audio_path, 'wb') as final_wav:
            final_wav.setnchannels(channels)
            final_wav.setsampwidth(sampwidth)
            final_wav.setframerate(sample_rate)
            for f_data in master_raw_frames:
                final_wav.writeframes(f_data)
                
        srt_path = os.path.join(temp_dir, "PHU_DE_SUB.srt")
        with open(srt_path, "w", encoding="utf-8-sig", newline="\n") as f:
            f.write("\n".join(srt_blocks))

        zip_filename = "Ket_Qua_Voicevox_Final.zip"
        with zipfile.ZipFile(zip_filename, 'w', zipfile.ZIP_DEFLATED) as zipf:
            zipf.write(audio_path, os.path.basename(audio_path))
            zipf.write(srt_path, os.path.basename(srt_path))
            for f in individual_files:
                zipf.write(f, f"Cac_Doan_Le/{os.path.basename(f)}")

        progress(1.0, desc="✅ Hoàn thành!")
        ket_qua = f"✅ HOÀN THÀNH {tong_so_cau} DÒNG!\n📦 File đã sẵn sàng để tải xuống."
        
        # CHỈ CẬP NHẬT AUDIO VÀ FILE Ở BƯỚC CUỐI CÙNG NÀY
        yield ket_qua, audio_path, zip_filename

    except Exception as e:
        yield f"❌ Lỗi! Chi tiết: {str(e)}", gr.update(), gr.update()
    finally:
        session.close()

# =====================================================================
# 2. Giao diện Gradio
# =====================================================================
giao_dien_da_chon = gr.themes.Ocean()

with gr.Blocks(theme=giao_dien_da_chon) as my_tool:
    gr.Markdown("# 🎙️ Sách Nói Voicevox")
    
    with gr.Row():
        with gr.Column():
            input_text = gr.Textbox(label="Nhập đoạn văn dài vào đây", lines=12)
            
            btn_clear_dot = gr.Button("🧹 Xóa nhanh dấu chấm (。) Ở CUỐI mỗi dòng (Kể cả trong ngoặc)", size="sm")
            def xoa_cham_truc_tiep(text):
                if text:
                    lines = text.split('\n')
                    new_lines = []
                    for line in lines:
                        if line.strip():
                            new_lines.append(re.sub(r'[。\.]+(["\'」』)\]}]*)$', r'\1', line.strip()))
                        else:
                            new_lines.append(line)
                    return '\n'.join(new_lines)
                return text
            btn_clear_dot.click(fn=xoa_cham_truc_tiep, inputs=input_text, outputs=input_text)

            voice_dropdown = gr.Dropdown(
                choices=list(VOICES.keys()), 
                value="Aoyama Ryusei (Giọng Nam - ID 13)",
                label="Chọn Giọng Voicevox"
            )
            
            speed_slider = gr.Slider(
                minimum=0.5, maximum=2.0, value=0.85, step=0.01, label="Tốc độ đọc"
            )
            
            with gr.Row():
                gap_min = gr.Number(value=340, label="Nghỉ Tối thiểu (ms)")
                gap_max = gr.Number(value=460, label="Nghỉ Tối đa (ms)")
            
            xoa_cham_cb = gr.Checkbox(label="Tự động xóa sạch dấu chấm (。) Ở CUỐI MỖI DÒNG khi tạo Audio & SRT", value=True)
                
            btn = gr.Button("Bắt đầu tạo Audio & Đóng gói ZIP", variant="primary")
            
        with gr.Column():
            output_audio = gr.Audio(label="Trình phát nhạc (Nghe thử file tổng)", type="filepath")
            output_text = gr.Textbox(label="Trạng thái hệ thống (Cập nhật liên tục)", lines=4)
            output_file = gr.File(label="Tải file ZIP về máy")
            
    btn.click(
        fn=xu_ly_va_doc, 
        inputs=[input_text, voice_dropdown, speed_slider, gap_min, gap_max, xoa_cham_cb], 
        outputs=[output_text, output_audio, output_file]
    )

my_tool.launch(share=True)
