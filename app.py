import streamlit as st
import streamlit.components.v1 as components
from youtube_analyzer import YouTubeAnalyzer
from audio_processor import AudioProcessor
from video_processor import VideoProcessor
import json
import os
from datetime import datetime
import glob
import pandas as pd
import shutil
import re

# 페이지 설정
st.set_page_config(
    page_title="YouTube 영상 분석 서비스",
    page_icon="🎥",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ---------------------------------------------------
# CSS 스타일 (간소화 + 테이블형 리스트 중심)
# ---------------------------------------------------
st.markdown("""
<style>
.main .block-container { max-width: 1200px; padding: 1rem 2rem; background-color: #fff; }
.custom-table { width:100%; border-collapse:collapse; margin-top:1rem; font-size:0.95rem; }
.custom-table th { background:#f2f4f8; padding:12px 10px; border-bottom:2px solid #dce1eb; text-align:left; font-weight:600; color:#333; }
.custom-table td { padding:10px 10px; border-bottom:1px solid #e6e9ef; color:#111; vertical-align:middle; }
.custom-table tr:hover { background:#f9fafc; }
.custom-table td:nth-child(1){width:18%;} .custom-table td:nth-child(2){width:18%;}
.custom-table td:nth-child(3){width:10%;text-align:right;} .custom-table td:nth-child(4){width:12%;text-align:right;}
.custom-table td:nth-child(5){width:8%;text-align:center;} .custom-table td:nth-child(6){width:8%;text-align:center;}
.custom-table td:nth-child(7){width:14%;} .custom-table td:nth-child(8){width:6%;text-align:center;}
.delete-btn {background:none;border:none;color:#dc3545;cursor:pointer;font-size:1.1rem;}
.delete-btn:hover {color:#a71d2a;}
.metadata-card { background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 1.5rem; border-radius: 10px; margin-bottom: 1rem; }
.metadata-table { width: 100%; border-collapse: collapse; margin-top: 1rem; }
.metadata-table th, .metadata-table td { padding: 12px; border: 1px solid #e0e0e0; }
.metadata-table th { background-color: #f5f5f5; font-weight: 600; color: #333; text-align: left; }
.metadata-table td { color: #555; background-color: #f9f9f9; }
.summary-card { background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%); padding: 1.5rem; border-radius: 10px; margin-bottom: 1rem; }
.video-container { position: relative; width: 100%; height: 200px; }
.video-container iframe { position: absolute; top: 0; left: 0; width: 100%; height: 100%; }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------
# 저장된 분석 결과 표시 (정상 HTML 렌더링 & 스타일 적용)
# ---------------------------------------------------
def parse_object_detection_txt(txt_file):
    """객체 분석 txt 파일을 파싱하여 JSON 형식으로 변환"""
    result = {
        "video_info": {},
        "detection_results": [],
        "analysis": {
            "total_frames": 0,
            "total_detections": 0,
            "class_statistics": {},
            "most_common_objects": []
        }
    }
    
    try:
        with open(txt_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 비디오 정보 추출
        video_id_match = re.search(r'비디오 ID: (.+)', content)
        if video_id_match:
            result["video_info"]["video_id"] = video_id_match.group(1)
        
        title_match = re.search(r'제목: (.+)', content)
        if title_match:
            result["video_info"]["title"] = title_match.group(1)
        
        length_match = re.search(r'길이: (\d+)초', content)
        if length_match:
            result["video_info"]["length"] = int(length_match.group(1))
        
        timestamp_match = re.search(r'분석 시간: (.+)', content)
        if timestamp_match:
            result["video_info"]["timestamp"] = timestamp_match.group(1)
        
        # 분석 요약 추출
        total_frames_match = re.search(r'총 프레임 수: (\d+)', content)
        if total_frames_match:
            result["analysis"]["total_frames"] = int(total_frames_match.group(1))
        
        total_detections_match = re.search(r'총 객체 발견: (\d+)', content)
        if total_detections_match:
            result["analysis"]["total_detections"] = int(total_detections_match.group(1))
        
        # 가장 많이 발견된 객체 추출
        most_common_section = re.search(r'=== 가장 많이 발견된 객체 ===(.*?)===', content, re.DOTALL)
        if most_common_section:
            lines = most_common_section.group(1).strip().split('\n')
            for line in lines:
                match = re.search(r'(\d+)\.\s*([^:]+):\s*(\d+)회', line)
                if match:
                    obj_name = match.group(2).strip()
                    count = int(match.group(3))
                    result["analysis"]["most_common_objects"].append([obj_name, count])
        
        # 클래스별 상세 통계 추출
        class_stats_section = re.search(r'=== 클래스별 상세 통계 ===(.*)$', content, re.DOTALL)
        if class_stats_section:
            lines = class_stats_section.group(1).strip().split('\n')
            current_class = None
            for line in lines:
                # 클래스 이름 (라인 끝에 콜론이 있으면)
                if ':' in line and not line.startswith('  -'):
                    current_class = line.strip().replace(':', '')
                    result["analysis"]["class_statistics"][current_class] = {"count": 0, "average_confidence": 0.0}
                
                # 발견 횟수
                count_match = re.search(r'발견 횟수: (\d+)', line)
                if count_match and current_class:
                    result["analysis"]["class_statistics"][current_class]["count"] = int(count_match.group(1))
                
                # 평균 신뢰도
                conf_match = re.search(r'평균 신뢰도: ([\d.]+)', line)
                if conf_match and current_class:
                    result["analysis"]["class_statistics"][current_class]["average_confidence"] = float(conf_match.group(1))
    
    except Exception as e:
        print(f"파싱 오류: {e}")
    
    return result

def show_saved_results():
    st.markdown("## 저장된 분석 결과")
    downloads_dir = "downloads"

    # -------------------- 폴더 확인 --------------------
    if not os.path.exists(downloads_dir):
        st.warning("downloads 폴더가 없습니다.")
        return

    # -------------------- 파일 목록 --------------------
    audio_files = glob.glob(os.path.join(downloads_dir, "transcript_*.json"))
    object_files_json = glob.glob(os.path.join(downloads_dir, "object_detection_*.json"))
    object_files_txt = glob.glob(os.path.join(downloads_dir, "object_detection_report_*.txt"))
    
    # JSON과 TXT 파일 중복 제거: 같은 타임스탬프를 가진 파일이 있으면 TXT 파일만 사용
    object_files = []
    processed_timestamps = set()
    
    for txt_file in object_files_txt:
        # 타임스탬프 추출 (object_detection_report_VIDEOID_TIMESTAMP 형식)
        base_name = os.path.basename(txt_file).replace(".txt", "")
        parts = base_name.split("_")
        ts = f"{parts[-2]}{parts[-1]}" if len(parts) >= 4 else None
        if ts:
            processed_timestamps.add(ts)
            object_files.append(txt_file)
    
    # JSON 파일 추가 (타임스탬프가 중복되지 않는 경우만)
    for json_file in object_files_json:
        # 타임스탬프 추출 (object_detection_VIDEOID_TIMESTAMP 형식)
        base_name = os.path.basename(json_file).replace(".json", "")
        parts = base_name.split("_")
        ts = f"{parts[2]}{parts[3]}" if len(parts) >= 4 else None
        if ts and ts not in processed_timestamps:
            object_files.append(json_file)

    if not audio_files and not object_files:
        st.info("저장된 결과가 없습니다.")
        return

    # -------------------- 그룹화 --------------------
    groups = {}
    for af in audio_files:
        try:
            with open(af, 'r', encoding='utf-8') as f:
                data = json.load(f)
            vid = data.get('video_id', 'unknown')
            ts = data.get('timestamp', 'unknown')
            audio_title = data.get('title', None)
            groups.setdefault(vid, {"video_id": vid, "title": None, "audio": None, "objects": [], "latest": ts})
            
            # 제목 저장 (아직 제목이 없을 때만 저장)
            if audio_title and not groups[vid].get("title"):
                groups[vid]["title"] = audio_title
            
            groups[vid]['audio'] = {
                "file": af,
                "duration": data.get("duration", 0),
                "text_length": data.get("text_length", 0),
                "language": data.get("language", "ko"),
                "timestamp": ts
            }
            if ts > groups[vid]["latest"]:
                groups[vid]["latest"] = ts
        except Exception:
            continue

    for of in object_files:
        try:
            # JSON 파일인지 TXT 파일인지 확인
            if of.endswith('.json'):
                with open(of, 'r', encoding='utf-8') as f:
                    data = json.load(f)
            elif of.endswith('.txt'):
                data = parse_object_detection_txt(of)
            else:
                continue
            
            vid = data.get("video_info", {}).get("video_id", "unknown")
            video_title = data.get("video_info", {}).get("title", None)
            fn = os.path.basename(of).replace(".json", "").replace(".txt", "")
            
            # 타임스탬프 추출
            if "_report_" in fn:
                # object_detection_report_WkN_YwkCM2k_20250828_135945 형식
                parts = fn.split("_")
                ts = f"{parts[-2]}{parts[-1]}" if len(parts) >= 4 else "unknown"
            else:
                # object_detection_WkN_YwkCM2k_20250828_135945 형식
                parts = fn.split("_")
                ts = f"{parts[2]}{parts[3]}" if len(parts) >= 4 else "unknown"
            
            groups.setdefault(vid, {"video_id": vid, "title": None, "audio": None, "objects": [], "latest": ts})
            
            # 제목 저장 (아직 제목이 없을 때만 저장)
            if video_title and not groups[vid].get("title"):
                groups[vid]["title"] = video_title
            
            # 중복 체크: 같은 타임스탬프가 이미 있는지 확인
            existing_timestamps = [obj["timestamp"] for obj in groups[vid]["objects"]]
            if ts not in existing_timestamps:
                # 객체 목록 추출 (most_common_objects에서)
                detections = []
                if "analysis" in data and "most_common_objects" in data["analysis"]:
                    for obj_name, count in data["analysis"]["most_common_objects"]:
                        detections.extend([obj_name] * count)
                else:
                    # 기존 형식 (detection_results에서)
                    detections = [
                        d.get("class_name", "unknown")
                        for r in data.get("detection_results", [])
                        for d in r.get("detections", [])
                    ]
                
                groups[vid]["objects"].append({
                    "file": of,
                    "timestamp": ts,
                    "objects": detections
                })
                if ts > groups[vid]["latest"]:
                    groups[vid]["latest"] = ts
        except Exception as e:
            print(f"객체 파일 처리 오류: {e}")
            continue

    # -------------------- 테이블 데이터 구성 --------------------
    rows = []
    analyzer = YouTubeAnalyzer()
    
    for vid, g in sorted(groups.items(), key=lambda x: x[1]['latest'], reverse=True):
        audio = g.get("audio")
        objs = g.get("objects", [])
        
        # 제목 가져오기 (저장된 제목 우선 사용)
        title = g.get("title", "제목 없음")
        
        # 저장된 제목이 없으면 YouTube API에서 가져오기
        if not title or title == "제목 없음":
            try:
                metadata = analyzer.get_video_metadata(vid)
                if metadata and 'title' in metadata:
                    title = metadata['title']
            except Exception:
                pass
        
        # title이 None이 아니고 너무 길면 자르기
        if title and len(title) > 50:
            title = title[:47] + "..."
        
        # title이 None이면 기본값으로 설정
        if not title:
            title = "제목 없음"
        
        rows.append({
            "영상 ID": vid,
            "제목": title,
            "분석일": g["latest"],
            "재생시간": f"{audio['duration']:.1f}초" if audio else "-",
            "텍스트 길이": f"{audio['text_length']:,}자" if audio else "-",
            "언어": audio["language"] if audio else "-",
            "객체 수": sum(len(o["objects"]) for o in objs if o.get("objects")) if objs else "-",
            "분석 유형": ", ".join(filter(None, ["음성" if audio else "", "객체" if objs else ""])) or "-"
        })

    # -------------------- CSS 스타일 --------------------
    st.markdown("""
    <style>
    .custom-table {
        width: 100%;
        border-collapse: collapse;
        margin-top: 20px;
    }
    .custom-table th, .custom-table td {
        border: 1px solid #444;
        padding: 8px;
        text-align: center;
        color: #ddd;
    }
    .custom-table th {
        background-color: #222;
        color: #fff;
        font-weight: bold;
    }
    .custom-table tr:nth-child(even) {
        background-color: #2a2a2a;
    }
    .custom-table tr:hover {
        background-color: #333;
    }
    .delete-btn {
        background: none;
        border: none;
        color: #ff6b6b;
        cursor: pointer;
        font-size: 16px;
    }
    </style>
    """, unsafe_allow_html=True)

    # -------------------- 리스트 형태로 표시 (뚜렷한 구분선) --------------------
    st.markdown("**총 분석 결과: " + str(len(rows)) + "개**")
    st.markdown("---")
    
    # 테이블 헤더 추가
    header_cols = st.columns([1.5, 3, 2, 1.5, 1.5, 0.8, 0.8, 1.2, 0.5, 1.5])
    with header_cols[0]:
        st.markdown("**영상 ID**")
    with header_cols[1]:
        st.markdown("**제목**")
    with header_cols[2]:
        st.markdown("**분석일**")
    with header_cols[3]:
        st.markdown("**재생시간**")
    with header_cols[4]:
        st.markdown("**텍스트 길이**")
    with header_cols[5]:
        st.markdown("**언어**")
    with header_cols[6]:
        st.markdown("**객체 수**")
    with header_cols[7]:
        st.markdown("**분석 유형**")
    with header_cols[8]:
        pass
    with header_cols[9]:
        st.markdown("**삭제**")
    
    st.markdown("---")
    
    # 각 행을 표 형식으로 표시
    for idx, r in enumerate(rows):
        # 각 행을 컨테이너로 감싸서 뚜렷한 구분선 적용
        with st.container():
            # 메트릭으로 정보 표시
            cols = st.columns([1.5, 3, 2, 1.5, 1.5, 0.8, 0.8, 1.2, 0.5, 1.5])
            
            with cols[0]:
                st.markdown(f"**{r['영상 ID']}**")
            with cols[1]:
                st.caption(r['제목'])
            with cols[2]:
                st.caption(r['분석일'])
            with cols[3]:
                st.caption(f"{r['재생시간']}")
            with cols[4]:
                st.caption(f"{r['텍스트 길이']}")
            with cols[5]:
                st.caption(f"{r['언어']}")
            with cols[6]:
                st.caption(f"{r['객체 수']}")
            with cols[7]:
                st.caption(f"{r['분석 유형']}")
            with cols[8]:
                pass  # 빈 공간
            with cols[9]:
                if st.button("삭제", key=f"delete_{r['영상 ID']}_{idx}", width='stretch'):
                    delete_analysis_result(r['영상 ID'], downloads_dir, groups)
                    st.rerun()
        
        # 행 간 구분선 (마지막 행 제외)
        if idx < len(rows) - 1:
            st.markdown("""
            <hr style="border: none; border-top: 2px solid #667eea; margin: 0.5rem 0;">
            """, unsafe_allow_html=True)

    # -------------------- 상세 보기 --------------------
    st.markdown("---")
    st.subheader("상세 정보 보기")

    # 제목 목록을 생성 (ID는 숨김)
    video_options = {}
    for r in rows:
        vid = r["영상 ID"]
        title = r["제목"]
        # 제목만 표시하고 ID는 값으로 사용
        if title and title != "제목 없음":
            video_options[f"{title}"] = vid
        else:
            video_options[f"{vid}"] = vid
    
    selected = st.selectbox("영상 제목 선택", list(video_options.keys()))

    if selected:
        selected_vid = video_options[selected]
        show_video_details(selected_vid, groups[selected_vid], downloads_dir)


# ---------------------------------------------------
# 삭제 기능
# ---------------------------------------------------
def delete_analysis_result(video_id, downloads_dir, groups):
    """영상 분석 결과를 삭제하는 함수"""
    if video_id not in groups:
        st.error(f"영상 ID '{video_id}'를 찾을 수 없습니다.")
        return
    
    group = groups[video_id]
    deleted_files = []
    deleted_dirs = []
    
    # 오디오 분석 파일 삭제
    if group.get('audio'):
        audio_file = group['audio']['file']
        if os.path.exists(audio_file):
            try:
                os.remove(audio_file)
                deleted_files.append(os.path.basename(audio_file))
            except Exception as e:
                st.error(f"오디오 파일 삭제 오류: {e}")
    
    # 객체 분석 파일 삭제
    if group.get('objects'):
        for obj_analysis in group['objects']:
            obj_file = obj_analysis['file']
            if os.path.exists(obj_file):
                try:
                    os.remove(obj_file)
                    deleted_files.append(os.path.basename(obj_file))
                except Exception as e:
                    st.error(f"객체 분석 파일 삭제 오류: {e}")
            
            # 대표 이미지 폴더 삭제
            timestamp = obj_analysis['timestamp']
            image_dir = os.path.join(downloads_dir, f"representative_images_{video_id}_{timestamp}")
            if os.path.exists(image_dir):
                try:
                    shutil.rmtree(image_dir)
                    deleted_dirs.append(os.path.basename(image_dir))
                except Exception as e:
                    st.error(f"이미지 폴더 삭제 오류: {e}")
    
    # 추가적으로 video_id가 포함된 모든 파일 삭제
    for file_pattern in [
        f"transcript_{video_id}.*",
        f"object_detection_{video_id}.*",
        f"{video_id}.wav"
    ]:
        for file_path in glob.glob(os.path.join(downloads_dir, file_pattern)):
            if file_path not in deleted_files:
                try:
                    os.remove(file_path)
                    deleted_files.append(os.path.basename(file_path))
                except Exception as e:
                    pass
    
    # 삭제 결과 표시
    if deleted_files or deleted_dirs:
        st.success(f"✅ '{video_id}' 분석 결과가 삭제되었습니다.")
        if deleted_files:
            st.info(f"삭제된 파일: {len(deleted_files)}개")
        if deleted_dirs:
            st.info(f"삭제된 폴더: {len(deleted_dirs)}개")
    else:
        st.warning("삭제할 파일이 없습니다.")



# ---------------------------------------------------
# 상세 정보 표시
# ---------------------------------------------------
def show_video_details(video_id, group, downloads_dir):
    
    # YouTube 분석기 초기화
    analyzer = YouTubeAnalyzer()
    metadata = None
    
    # 1. 영상 메타데이터 섹션
    try:
        # 메타데이터 가져오기
        metadata = analyzer.get_formatted_metadata(f"https://www.youtube.com/watch?v={video_id}")
        
        # 메타데이터 카드
        with st.container():
            
            # 제목
            st.markdown(f"### {metadata['title']}")
            
            # 메타데이터를 깔끔한 표로 표시
            category_map = {
                '1': '영화 & 애니메이션', '2': '자동차', '10': '음악', '15': '애완동물 & 동물',
                '17': '스포츠', '19': '여행 & 이벤트', '20': '게임', '22': '인물 & 블로그',
                '23': '코미디', '24': '엔터테인먼트', '25': '뉴스 & 정치', '26': '하우투 & 스타일',
                '27': '교육', '28': '과학 & 기술', '29': '비영리 & 사회운동'
            }
            category_name = category_map.get(metadata.get('category_id', ''), 
                                            f"카테고리 {metadata.get('category_id', '없음')}" if metadata.get('category_id') else '없음')
            
            tags_str = ', '.join(metadata.get('tags', [])[:5]) if metadata.get('tags') else '없음'
            if metadata.get('tags') and len(metadata['tags']) > 5:
                tags_str += f' (총 {len(metadata["tags"])}개)'
            
            default_lang = metadata.get('default_language', '없음') or '없음'
            audio_lang = metadata.get('default_audio_language', '없음') or '없음'
            
            st.markdown("""
            <table class="metadata-table">
                <thead>
                    <tr>
                        <th>항목</th>
                        <th>정보</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td>채널명</td>
                        <td>{}</td>
                    </tr>
                    <tr>
                        <td>업로드 날짜</td>
                        <td>{}</td>
                    </tr>
                    <tr>
                        <td>재생시간</td>
                        <td>{}</td>
                    </tr>
                    <tr>
                        <td>조회수</td>
                        <td>{}</td>
                    </tr>
                    <tr>
                        <td>좋아요</td>
                        <td>{}</td>
                    </tr>
                    <tr>
                        <td>댓글 수</td>
                        <td>{}</td>
                    </tr>
                    <tr>
                        <td>태그</td>
                        <td>{}</td>
                    </tr>
                    <tr>
                        <td>카테고리</td>
                        <td>{}</td>
                    </tr>
                    <tr>
                        <td>기본 언어</td>
                        <td>{}</td>
                    </tr>
                    <tr>
                        <td>오디오 언어</td>
                        <td>{}</td>
                    </tr>
                </tbody>
            </table>
            """.format(
                metadata['channel_title'],
                metadata['formatted_published_at'],
                metadata['formatted_duration'],
                metadata['formatted_view_count'],
                metadata['formatted_like_count'],
                metadata['formatted_comment_count'],
                tags_str,
                category_name,
                default_lang,
                audio_lang
            ), unsafe_allow_html=True)
    
    except Exception as e:
        st.warning(f"메타데이터를 가져올 수 없습니다: {str(e)}")
    
    # 2. 원본 영상 & 썸네일 섹션
    st.markdown("---")
    st.markdown("### 원본 영상 & 썸네일")
    
    col_video, col_thumbnail = st.columns([2, 1])
    
    with col_video:
        st.markdown("#### 원본 영상")
        embed_url = f"https://www.youtube.com/embed/{video_id}"
        st.markdown(f"""
        <div class="video-container">
            <iframe 
                width="100%" 
                height="200" 
                src="{embed_url}" 
                frameborder="0" 
                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" 
                allowfullscreen>
            </iframe>
        </div>
        """, unsafe_allow_html=True)
    
    with col_thumbnail:
        st.markdown("#### 썸네일")
        try:
            if metadata and metadata.get('thumbnail_url'):
                st.image(metadata['thumbnail_url'], caption="영상 썸네일", width='stretch')
            else:
                st.write("썸네일을 불러올 수 없습니다.")
        except:
            st.write("썸네일을 불러올 수 없습니다.")
    
    # 3. 오디오 분석 섹션
    if group.get("audio"):
        st.markdown("---")
        st.markdown("### 음성 분석 및 요약")
        
        a = group["audio"]
        
        with st.container():
        
            
            # 기본 정보
            col_audio1, col_audio2, col_audio3 = st.columns(3)
            with col_audio1:
                st.metric("음성 길이", f"{int(a.get('duration', 0))}초")
            with col_audio2:
                st.metric("텍스트 길이", f"{a.get('text_length', 0)}자")
            with col_audio3:
                st.metric("감지 언어", a.get('language', 'ko'))
            
            # JSON 파일에서 상세 정보 읽기
            try:
                with open(a["file"], "r", encoding="utf-8") as f:
                    audio_data = json.load(f)
                
                # 스마트 요약
                st.markdown("##### 스마트 요약")
                if audio_data.get('summary'):
                    st.write(audio_data['summary'])
                else:
                    st.write("요약 정보가 없습니다.")
                
                # 핵심 포인트
                if audio_data.get('key_points'):
                    st.markdown("##### 핵심 포인트")
                    for i, point in enumerate(audio_data['key_points'], 1):
                        st.write(f"**{i}.** {point}")
                
                # 타임라인
                if audio_data.get('timeline'):
                    st.markdown("##### 타임라인")
                    timeline = audio_data['timeline']
                    
                    # 타임라인을 탭으로 표시
                    tab_names = [f"{item['time']}" for item in timeline[:5]]
                    if len(timeline) > 5:
                        tab_names.append("더보기...")
                    
                    tabs = st.tabs(tab_names)
                    
                    for i, tab in enumerate(tabs):
                        with tab:
                            if i < len(timeline):
                                item = timeline[i]
                                if item.get('is_key'):
                                    st.markdown(f"**⭐ {item['time']}** - {item['text']}")
                                else:
                                    st.markdown(f"**{item['time']}** - {item['text']}")
                            elif i == len(timeline) - 1 and len(timeline) > 5:
                                for item in timeline[5:]:
                                    if item.get('is_key'):
                                        st.markdown(f"**⭐ {item['time']}** - {item['text']}")
                                    else:
                                        st.markdown(f"**{item['time']}** - {item['text']}")
                
                # 전체 텍스트
                with st.expander("전체 음성 인식 텍스트 보기", expanded=False):
                    if audio_data.get('full_text'):
                        st.write(audio_data['full_text'])
                    else:
                        st.write("전체 텍스트 정보가 없습니다.")
            
            except Exception as e:
                st.error(f"오디오 데이터를 불러올 수 없습니다: {str(e)}")

    # 4. 객체 분석 섹션
    if group.get("objects"):
        st.markdown("---")
        st.markdown("### 객체 분석 결과")
        
        for obj_a in group["objects"]:
            st.write(f"분석 시각: {obj_a['timestamp']}")
            
            try:
                # JSON 파일인지 TXT 파일인지 확인
                if obj_a["file"].endswith('.json'):
                    with open(obj_a["file"], 'r', encoding='utf-8') as f:
                        object_data = json.load(f)
                elif obj_a["file"].endswith('.txt'):
                    object_data = parse_object_detection_txt(obj_a["file"])
                else:
                    continue
                
                analysis = object_data.get('analysis', {})
                
                # 분석 요약
                col_obj1, col_obj2, col_obj3 = st.columns(3)
                with col_obj1:
                    st.metric("총 프레임 수", analysis.get('total_frames', 0))
                with col_obj2:
                    st.metric("총 객체 발견", analysis.get('total_detections', 0))
                with col_obj3:
                    st.metric("발견된 클래스 수", len(analysis.get('class_statistics', {})))
                
                # 가장 많이 발견된 객체
                st.markdown("##### 가장 많이 발견된 객체")
                most_common = analysis.get('most_common_objects', [])
                if most_common:
                    for i, (obj_name, count) in enumerate(most_common[:5], 1):
                        st.write(f"{i}. **{obj_name}**: {count}회")
                
                # 클래스별 상세 통계
                st.markdown("##### 클래스별 상세 통계")
                class_stats = analysis.get('class_statistics', {})
                for class_name, stats in class_stats.items():
                    with st.expander(f"{class_name} ({stats['count']}회)", expanded=False):
                        st.write(f"**발견 횟수**: {stats['count']}")
                        st.write(f"**평균 신뢰도**: {stats.get('average_confidence', 0):.3f}")
                        
                        # 대표 이미지 표시 (원본 + 객체인식 프레임)
                        original_files = glob.glob(f"downloads/representative_images_{video_id}_*/{class_name}_*_original.png")
                        detected_files = glob.glob(f"downloads/representative_images_{video_id}_*/{class_name}_*_detected.png")
                        
                        # 기존 형식 호환성: _original이나 _detected가 없는 경우
                        if not original_files and not detected_files:
                            img_files = glob.glob(f"downloads/representative_images_{video_id}_*/{class_name}_*.png")
                            if img_files:
                                st.markdown("**대표 이미지**:")
                                cols = st.columns(min(len(img_files), 3))
                                for i, img_file in enumerate(img_files[:3]):
                                    with cols[i]:
                                        st.image(img_file, caption=f"{class_name} (신뢰도: {img_file.split('_')[-1].split('.')[0]})")
                        else:
                            # 원본과 객체인식 프레임을 나란히 표시
                            for i, (original_file, detected_file) in enumerate(zip(original_files[:3], detected_files[:3])):
                                st.markdown(f"**대표 이미지 {i+1}**")
                                col1, col2 = st.columns(2)
                                with col1:
                                    # 신뢰도 추출
                                    conf = detected_file.split('_')[-2] if detected_file else "N/A"
                                    st.image(original_file, caption=f"원본 이미지 (신뢰도: {conf})", width='stretch')
                                with col2:
                                    st.image(detected_file, caption=f"객체 인식 프레임 (신뢰도: {conf})", width='stretch')
                                st.markdown("---")
            
            except Exception as e:
                st.error(f"객체 분석 데이터를 불러올 수 없습니다: {str(e)}")
                # 폴백: 간단한 객체 목록 표시
                if obj_a.get("objects"):
                    from collections import Counter
                    cnt = Counter(obj_a["objects"])
                    for k, v in cnt.most_common(5):
                        st.write(f"• {k}: {v}개")


def show_new_analysis():
    """새 분석 화면을 보여주는 함수"""
    st.markdown('<h1 class="main-header">새 영상 분석</h1>', unsafe_allow_html=True)
    st.markdown('<p class="main-subtitle">YouTube 영상 분석 서비스에 오신 것을 환영합니다! YouTube 영상의 메타데이터, 음성 분석 및 요약, 객체 인식을 제공합니다</p>', unsafe_allow_html=True)
    
    # URL 입력과 분석 버튼
    col_url, col_btn = st.columns([3, 1])
    
    with col_url:
        url_input = st.text_input(
            "YouTube URL을 입력하세요 (예: https://www.youtube.com/watch?v=...)",
            placeholder="https://www.youtube.com/watch?v=...",
            help="YouTube 영상의 URL을 복사해서 붙여넣으세요",
            key="url_input_main",
            label_visibility="visible"
        )
    
    with col_btn:
        st.markdown("<br>", unsafe_allow_html=True)  # 버튼 위치 조정
        analyze_button = st.button("분석 시작", type="primary", width='stretch', key="analyze_button")
    
    # 분석 옵션
    st.markdown("---")
    st.markdown("### 분석 옵션")
    
    analyze_metadata = st.checkbox("메타데이터 분석", value=True, help="영상의 기본 정보를 분석합니다")
    analyze_audio = st.checkbox("음성 분석 및 요약", value=True, help="음원 추출 → STT → 스마트 요약 및 타임라인 (추천)")
    analyze_objects = st.checkbox("객체 분석", value=False, help="영상에서 객체를 인식하고 분석합니다")
    
    return url_input, analyze_metadata, analyze_audio, analyze_objects, analyze_button

def main():
    # 메인 화면에 탭으로 메뉴 선택
    tab1, tab2 = st.tabs(["+ 새 분석", "저장된 분석 결과"])
    
    # 분석 입력값 초기화
    url_input = None
    analyze_metadata = False
    analyze_audio = False
    analyze_objects = False
    analyze_button = False
    
    # 새 분석 탭
    with tab1:
        url_input, analyze_metadata, analyze_audio, analyze_objects, analyze_button = show_new_analysis()
    
    # 저장된 결과 탭
    with tab2:
        show_saved_results()
    
    # 분석 실행 (새 분석 탭에서만 실행)
    if url_input and analyze_button:
        try:
            # YouTube 분석기 초기화
            analyzer = YouTubeAnalyzer()
            audio_processor = AudioProcessor()
            
            # 전체 분석 단계 계산
            total_steps = 1  # 메타데이터는 항상 실행
            if analyze_audio:
                total_steps += 1
            if analyze_objects:
                total_steps += 1
            
            # 프로그래스 바 초기화
            progress_bar = st.progress(0)
            status_text = st.empty()
            
            current_step = 0
            
            # 메타데이터 가져오기 (항상 필요)
            current_step += 1
            progress_bar.progress(current_step / total_steps)
            status_text.text(f"영상 메타데이터 분석 중... ({current_step}/{total_steps})")
            
            metadata = analyzer.get_formatted_metadata(url_input)
            
            # 음성 분석 및 요약
            audio_data = None
            if analyze_audio:
                current_step += 1
                progress_bar.progress(current_step / total_steps)
                status_text.text(f"음원 추출 중... ({current_step}/{total_steps})")
                
                try:
                    # 기존 결과 파일이 있는지 확인
                    video_id = analyzer.extract_video_id(url_input)
                    if video_id:
                        # 기존 오디오 분석 결과 파일 찾기
                        downloads_dir = "downloads"
                        if os.path.exists(downloads_dir):
                            json_files = [f for f in os.listdir(downloads_dir) 
                                        if f.startswith(f"transcript_{video_id}") and f.endswith('.json')]
                            if json_files:
                                # 가장 최근 파일 선택
                                latest_file = sorted(json_files)[-1]
                                with open(os.path.join(downloads_dir, latest_file), 'r', encoding='utf-8') as f:
                                    audio_data = json.load(f)
                                    st.info(f"✅ 기존 음성 분석 결과를 사용합니다: {latest_file}")
                            else:
                                # 새로운 오디오 분석 실행
                                status_text.text(f"음원 추출 중... ({current_step}/{total_steps})")
                                audio_data = audio_processor.process_youtube_video(url_input)
                                
                                if audio_data and "error" not in audio_data:
                                    st.success("✅ 음성 분석 완료!")
                                else:
                                    st.error("❌ 음성 분석 실패")
                except ValueError as ve:
                    # 구체적인 오류 메시지 표시 (DRM, 비공개 등)
                    st.error(f"❌ 음성 분석 실패: {str(ve)}")
                    audio_data = {"error": str(ve)}
                except Exception as e:
                    st.warning(f"⚠️ 음성 분석 실패: {str(e)}")
                    audio_data = None
            
            # 객체 분석
            object_data = None
            if analyze_objects:
                current_step += 1
                progress_bar.progress(current_step / total_steps)
                status_text.text(f"객체 분석 중... ({current_step}/{total_steps})")
                
                video_id = analyzer.extract_video_id(url_input)
                if video_id:
                    # 기존 분석 결과 파일이 있는지 확인
                    downloads_dir = "downloads"
                    existing_files = []
                    
                    if os.path.exists(downloads_dir):
                        # JSON 파일 찾기
                        json_files = [f for f in os.listdir(downloads_dir) 
                                    if f.startswith(f"object_detection_{video_id}") and f.endswith('.json')]
                        # TXT 파일 찾기
                        txt_files = [f for f in os.listdir(downloads_dir) 
                                    if f.startswith(f"object_detection_report_{video_id}") and f.endswith('.txt')]
                        existing_files = json_files + txt_files
                    
                    if existing_files:
                        # 기존 파일 사용
                        latest_file = sorted(existing_files)[-1]
                        file_path = os.path.join(downloads_dir, latest_file)
                        
                        if latest_file.endswith('.json'):
                            with open(file_path, 'r', encoding='utf-8') as f:
                                object_data = json.load(f)
                        elif latest_file.endswith('.txt'):
                            object_data = parse_object_detection_txt(file_path)
                        
                        st.info(f"✅ 기존 객체 분석 결과를 사용합니다: {latest_file}")
                    else:
                        # 새로운 객체 분석 실행
                        try:
                            status_text.text(f"비디오 다운로드 중... ({current_step}/{total_steps})")
                            video_processor = VideoProcessor()
                            
                            status_text.text(f"프레임 추출 및 객체 인식 중... ({current_step}/{total_steps})")
                            object_data = video_processor.process_youtube_video(url_input)
                            
                            if object_data and "error" not in object_data:
                                st.success("✅ 객체 분석 완료!")
                            else:
                                st.error(f"❌ 객체 분석 실패: {object_data.get('error', '알 수 없는 오류')}")
                                object_data = None
                        except Exception as e:
                            st.error(f"❌ 객체 분석 실패: {str(e)}")
                            object_data = None
            
            # 분석 완료
            progress_bar.progress(1.0)
            status_text.text("✅ 모든 분석이 완료되었습니다!")
            
            # 잠시 후 프로그래스 바 숨기기
            import time
            time.sleep(1)
            progress_bar.empty()
            status_text.empty()
                
            # 1. 영상 메타데이터 섹션
            if analyze_metadata:
                st.markdown("### 영상 메타데이터")
                
                # 메타데이터 카드
                with st.container():
                    st.markdown("""
                    <div class="metadata-card">
                        <h4 style="color: white; margin-bottom: 1rem;">영상 정보</h4>
                    </div>
                    """, unsafe_allow_html=True)
                    
                    # 제목
                    st.markdown(f"### {metadata['title']}")
                    
                    # 메타데이터를 깔끔한 표로 표시
                    # 카테고리 ID를 실제 카테고리명으로 변환
                    category_map = {
                        '1': '영화 & 애니메이션', '2': '자동차', '10': '음악', '15': '애완동물 & 동물',
                        '17': '스포츠', '19': '여행 & 이벤트', '20': '게임', '22': '인물 & 블로그',
                        '23': '코미디', '24': '엔터테인먼트', '25': '뉴스 & 정치', '26': '하우투 & 스타일',
                        '27': '교육', '28': '과학 & 기술', '29': '비영리 & 사회운동'
                    }
                    category_name = category_map.get(metadata.get('category_id', ''), 
                                                    f"카테고리 {metadata.get('category_id', '없음')}" if metadata.get('category_id') else '없음')
                    
                    # 태그를 문자열로 변환
                    tags_str = ', '.join(metadata.get('tags', [])[:5]) if metadata.get('tags') else '없음'
                    if metadata.get('tags') and len(metadata['tags']) > 5:
                        tags_str += f' (총 {len(metadata["tags"])}개)'
                    
                    # 기본 언어와 오디오 언어
                    default_lang = metadata.get('default_language', '없음') or '없음'
                    audio_lang = metadata.get('default_audio_language', '없음') or '없음'
                    
                    st.markdown("""
                    <table class="metadata-table">
                        <thead>
                            <tr>
                                <th>항목</th>
                                <th>정보</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr>
                                <td>채널명</td>
                                <td>{}</td>
                            </tr>
                            <tr>
                                <td>업로드 날짜</td>
                                <td>{}</td>
                            </tr>
                            <tr>
                                <td>재생시간</td>
                                <td>{}</td>
                            </tr>
                            <tr>
                                <td>조회수</td>
                                <td>{}</td>
                            </tr>
                            <tr>
                                <td>좋아요</td>
                                <td>{}</td>
                            </tr>
                            <tr>
                                <td>댓글 수</td>
                                <td>{}</td>
                            </tr>
                            <tr>
                                <td>태그</td>
                                <td>{}</td>
                            </tr>
                            <tr>
                                <td>카테고리</td>
                                <td>{}</td>
                            </tr>
                            <tr>
                                <td>기본 언어</td>
                                <td>{}</td>
                            </tr>
                            <tr>
                                <td>오디오 언어</td>
                                <td>{}</td>
                            </tr>
                        </tbody>
                    </table>
                    """.format(
                        metadata['channel_title'],
                        metadata['formatted_published_at'],
                        metadata['formatted_duration'],
                        metadata['formatted_view_count'],
                        metadata['formatted_like_count'],
                        metadata['formatted_comment_count'],
                        tags_str,
                        category_name,
                        default_lang,
                        audio_lang
                    ), unsafe_allow_html=True)
                
                st.markdown("---")
            
            # 2. 추가 정보 섹션 (메타데이터 바로 아래)
            st.markdown("### 추가 정보")
            
            # 영상 설명
            st.markdown("#### 영상 설명")
            with st.expander("영상 설명 보기", expanded=False):
                st.write(metadata['description'])
            
            st.markdown("---")
            
            # 3. 원본 영상 및 썸네일 섹션
            st.markdown("### 원본 영상 & 썸네일")
            
            # 가로로 정렬된 영상과 썸네일
            col_video, col_thumbnail = st.columns([2, 1])
            
            with col_video:
                st.markdown("#### 원본 영상")
                # YouTube 영상 임베드 (작은 사이즈)
                st.markdown(f"""
                <div class="video-container">
                    <iframe 
                        width="100%" 
                        height="200" 
                        src="{metadata['embed_url']}" 
                        frameborder="0" 
                        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" 
                        allowfullscreen>
                    </iframe>
                </div>
                """, unsafe_allow_html=True)
            
            with col_thumbnail:
                st.markdown("#### 썸네일")
                if metadata.get('thumbnail_url'):
                    st.image(metadata['thumbnail_url'], caption="영상 썸네일", width='stretch')
                else:
                    st.write("썸네일을 불러올 수 없습니다.")
            
            st.markdown("---")
            
            # 4. 분석 결과 섹션들
            st.markdown("### 분석 결과")
            
            # 음성 분석 및 요약 섹션
            if analyze_audio and audio_data and "error" not in audio_data:
                st.markdown("#### 음성 분석 및 요약")
                
                with st.container():
                    st.markdown("""
                    <div class="summary-card">
                        <h4 style="color: white; margin-bottom: 1rem;">음성 인식 및 스마트 요약</h4>
                    </div>
                    """, unsafe_allow_html=True)
                    
                    # 기본 정보
                    col_audio1, col_audio2, col_audio3 = st.columns(3)
                    with col_audio1:
                        st.metric("음성 길이", f"{int(audio_data.get('duration', 0))}초")
                    with col_audio2:
                        st.metric("텍스트 길이", f"{audio_data.get('text_length', 0)}자")
                    with col_audio3:
                        st.metric("감지 언어", audio_data.get('language', 'ko'))
                    
                    # 스마트 요약
                    st.markdown("##### 스마트 요약")
                    st.write(audio_data.get('summary', ''))
                    
                    # 핵심 포인트
                    if audio_data.get('key_points'):
                        st.markdown("##### 핵심 포인트")
                        for i, point in enumerate(audio_data['key_points'], 1):
                            st.write(f"**{i}.** {point}")
                    
                    # 타임라인
                    if audio_data.get('timeline'):
                        st.markdown("##### 타임라인")
                        timeline = audio_data['timeline']
                        
                        # 타임라인을 탭으로 표시
                        tab_names = [f"{item['time']}" for item in timeline[:5]]  # 최대 5개 탭
                        if len(timeline) > 5:
                            tab_names.append("더보기...")
                        
                        tabs = st.tabs(tab_names)
                        
                        for i, tab in enumerate(tabs):
                            with tab:
                                if i < len(timeline):
                                    item = timeline[i]
                                    if item.get('is_key'):
                                        st.markdown(f"**⭐ {item['time']}** - {item['text']}")
                                    else:
                                        st.markdown(f"**{item['time']}** - {item['text']}")
                                elif i == len(timeline) - 1 and len(timeline) > 5:
                                    # 더보기 탭
                                    for item in timeline[5:]:
                                        if item.get('is_key'):
                                            st.markdown(f"**⭐ {item['time']}** - {item['text']}")
                                        else:
                                            st.markdown(f"**{item['time']}** - {item['text']}")
                    
                    # 전체 텍스트 (접을 수 있게)
                    with st.expander("전체 음성 인식 텍스트 보기", expanded=False):
                        st.write(audio_data.get('full_text', ''))
                
                st.markdown("---")
            
            # 객체 분석 섹션
            if analyze_objects and object_data:
                st.markdown("#### 객체 분석 결과")
                
                with st.container():
                    st.markdown("""
                    <div class="metadata-card">
                        <h4 style="color: white; margin-bottom: 1rem;">객체 인식 결과</h4>
                    </div>
                    """, unsafe_allow_html=True)
                    
                    analysis = object_data.get('analysis', {})
                    
                    # 분석 요약
                    col_obj1, col_obj2, col_obj3 = st.columns(3)
                    with col_obj1:
                        st.metric("총 프레임 수", analysis.get('total_frames', 0))
                    with col_obj2:
                        st.metric("총 객체 발견", analysis.get('total_detections', 0))
                    with col_obj3:
                        st.metric("발견된 클래스 수", len(analysis.get('class_statistics', {})))
                    
                    # 가장 많이 발견된 객체
                    st.markdown("##### 가장 많이 발견된 객체")
                    most_common = analysis.get('most_common_objects', [])
                    if most_common:
                        for i, (obj_name, count) in enumerate(most_common[:5], 1):
                            st.write(f"{i}. **{obj_name}**: {count}회")
                    
                    # 클래스별 상세 통계
                    st.markdown("##### 클래스별 상세 통계")
                    class_stats = analysis.get('class_statistics', {})
                    for class_name, stats in class_stats.items():
                        with st.expander(f"{class_name} ({stats['count']}회)", expanded=False):
                            st.write(f"**발견 횟수**: {stats['count']}")
                            st.write(f"**평균 신뢰도**: {stats.get('average_confidence', 0):.3f}")
                            
                            # 대표 이미지 표시 (원본 + 객체인식 프레임)
                            video_id = object_data.get('video_info', {}).get('video_id', '')
                            import glob
                            original_files = glob.glob(f"downloads/representative_images_{video_id}_*/{class_name}_*_original.png")
                            detected_files = glob.glob(f"downloads/representative_images_{video_id}_*/{class_name}_*_detected.png")
                            
                            # 기존 형식 호환성: _original이나 _detected가 없는 경우
                            if not original_files and not detected_files:
                                img_files = glob.glob(f"downloads/representative_images_{video_id}_*/{class_name}_*.png")
                                if img_files:
                                    st.markdown("**대표 이미지**:")
                                    cols = st.columns(min(len(img_files), 3))
                                    for i, img_file in enumerate(img_files[:3]):
                                        with cols[i]:
                                            st.image(img_file, caption=f"{class_name} (신뢰도: {img_file.split('_')[-1].split('.')[0]})")
                            else:
                                # 원본과 객체인식 프레임을 나란히 표시
                                for i, (original_file, detected_file) in enumerate(zip(original_files[:3], detected_files[:3])):
                                    st.markdown(f"**대표 이미지 {i+1}**")
                                    col1, col2 = st.columns(2)
                                    with col1:
                                        # 신뢰도 추출
                                        conf = detected_file.split('_')[-2] if detected_file else "N/A"
                                        st.image(original_file, caption=f"원본 이미지 (신뢰도: {conf})", width='stretch')
                                    with col2:
                                        st.image(detected_file, caption=f"객체 인식 프레임 (신뢰도: {conf})", width='stretch')
                                    st.markdown("---")
                
                st.markdown("---")
            
            # 성공 메시지
            completed_analyses = []
            if analyze_metadata:
                completed_analyses.append("메타데이터")
            if analyze_audio and audio_data and "error" not in audio_data:
                completed_analyses.append("음성 분석 및 요약")
            if analyze_objects and object_data:
                completed_analyses.append("객체 분석")
            
            if completed_analyses:
                st.success(f"✅ {' + '.join(completed_analyses)} 분석이 완료되었습니다!")
            else:
                st.success("✅ 분석이 완료되었습니다!")
                
        except Exception as e:
            st.error(f"❌ 오류가 발생했습니다: {str(e)}")
            st.markdown("""
            <div class="error-message">
                <strong>문제 해결 방법:</strong><br>
                1. YouTube URL이 올바른지 확인하세요<br>
                2. DRM 보호 영상은 다운로드할 수 없습니다 (다른 공개 영상 시도)<br>
                3. 비공개 또는 제한된 영상은 분석할 수 없습니다<br>
                4. YouTube API 키가 올바르게 설정되었는지 확인하세요<br>
                5. API 할당량이 남아있는지 확인하세요
            </div>
            """, unsafe_allow_html=True)
    
    elif not url_input and not analyze_button:
        # 초기 화면 - 비어있음
        pass

if __name__ == "__main__":
    main()
