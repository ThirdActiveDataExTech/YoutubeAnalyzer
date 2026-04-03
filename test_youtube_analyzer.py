#!/usr/bin/env python3
"""
YouTube 분석기 테스트 스크립트
"""

import os
from dotenv import load_dotenv
from youtube_analyzer import YouTubeAnalyzer

def test_youtube_analyzer():
    """YouTube 분석기 기능을 테스트합니다."""
    load_dotenv()
    
    # API 키 확인
    api_key = os.getenv('YOUTUBE_API_KEY')
    if not api_key:
        print("❌ YouTube API 키가 설정되지 않았습니다.")
        print("env_example.txt 파일을 참고하여 .env 파일을 생성하세요.")
        return
    
    print("✅ YouTube API 키가 설정되었습니다.")
    
    # 테스트 URL
    test_urls = [
        "https://www.youtube.com/watch?v=7_rae5no0vI",
        "https://www.youtube.com/watch?v=hqPD6lr_ivA",
        "https://www.youtube.com/watch?v=ggPonUHbwpk",
        "https://www.youtube.com/watch?v=2EtBxXrgbK0"
    ]
    
    analyzer = YouTubeAnalyzer()
    
    for i, url in enumerate(test_urls, 1):
        print(f"\n🔍 테스트 {i}: {url}")
        print("-" * 50)
        
        try:
            # 비디오 ID 추출 테스트
            video_id = analyzer.extract_video_id(url)
            print(f"비디오 ID: {video_id}")
            
            if video_id:
                # 메타데이터 가져오기 테스트
                metadata = analyzer.get_formatted_metadata(url)
                
                print(f"제목: {metadata['title']}")
                print(f"채널: {metadata['channel_title']}")
                print(f"재생시간: {metadata['formatted_duration']}")
                print(f"조회수: {metadata['formatted_view_count']}")
                print(f"좋아요: {metadata['formatted_like_count']}")
                print(f"댓글 수: {metadata['formatted_comment_count']}")
                print(f"업로드 날짜: {metadata['formatted_published_at']}")
                
                print("✅ 테스트 성공!")
            else:
                print("❌ 비디오 ID 추출 실패")
                
        except Exception as e:
            print(f"❌ 오류 발생: {str(e)}")
    
    print("\n🎉 테스트 완료!")

if __name__ == "__main__":
    test_youtube_analyzer()

