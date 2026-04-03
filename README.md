# YouTube 영상 분석 서비스

YouTube 영상 URL을 입력하면 영상을 분석하고 메타데이터를 추출하여 표시하는 웹 애플리케이션입니다.

## 주요 기능

- YouTube 영상 URL 입력 및 분석
- 영상 메타데이터 추출 (제목, 댓글 수, 좋아요 수, 설명 등)
- 원본 영상 재생
- 영상 요약 생성 (AI 기반)

## 설치 및 실행

1. 필요한 패키지 설치:
```bash
pip install -r requirements.txt
```

2. 환경 변수 설정:
`.env` 파일을 생성하고 YouTube API 키를 설정하세요:
```
YOUTUBE_API_KEY=your_youtube_api_key_here
OPENAI_API_KEY=your_openai_api_key_here
```

3. 애플리케이션 실행:
```bash
streamlit run app.py
```

## 프로젝트 구조

```
YoutubeAnalyzer/
├── app.py                    # 메인 Streamlit 애플리케이션
├── youtube_analyzer.py       # YouTube API 관련 기능
├── video_processor.py        # 영상 프레임/객체 분석
├── audio_processor.py        # 오디오 처리/전사/요약
├── generate_html_report.py  # 결과 리포트 생성
├── batch_analyze.py         # 배치 분석 스크립트
├── youtube_caption_extractor.py
├── youtube_simple_caption.py
├── requirements.txt          # 필요한 패키지 목록
├── requirements_essential.txt
├── env_example.txt          # 환경 변수 예시(플레이스홀더)
├── test_metadata_extraction.py
├── test_youtube_analyzer.py
└── README.md                 # 프로젝트 설명서
```

`data/`, `models/`, `local/`, `logs/`, `reports/` 및 `downloads/`, `yolov8n.pt`(로컬 사용용)는 `.gitignore`로 제외되어 GitHub에는 소스 코드 위주로만 올라갑니다.

## 사용법

1. 웹 브라우저에서 `http://localhost:8501` 접속
2. YouTube 영상 URL 입력
3. "분석하기" 버튼 클릭
4. 메타데이터와 요약 결과 확인

