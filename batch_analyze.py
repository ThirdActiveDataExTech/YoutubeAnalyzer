#!/usr/bin/env python3
"""
YouTube 영상 배치 분석 스크립트
여러 영상을 한 번에 분석합니다.
"""

import os
from dotenv import load_dotenv
from youtube_analyzer import YouTubeAnalyzer
from audio_processor import AudioProcessor
import json

def batch_analyze_videos(urls):
    """여러 YouTube 영상을 배치로 분석합니다."""
    load_dotenv()
    
    # API 키 확인
    api_key = os.getenv('YOUTUBE_API_KEY')
    if not api_key:
        print("❌ YouTube API 키가 설정되지 않았습니다.")
        return
    
    print("✅ YouTube API 키가 설정되었습니다.\n")
    
    analyzer = YouTubeAnalyzer()
    audio_processor = AudioProcessor()
    
    results = []
    
    for i, url in enumerate(urls, 1):
        print(f"\n{'='*60}")
        print(f"🔍 영상 {i}/{len(urls)} 분석 중: {url}")
        print(f"{'='*60}")
        
        try:
            # 비디오 ID 추출
            video_id = analyzer.extract_video_id(url)
            if not video_id:
                print(f"❌ 비디오 ID 추출 실패: {url}")
                continue
            
            print(f"📹 비디오 ID: {video_id}")
            
            # 메타데이터 가져오기
            print("📊 메타데이터 분석 중...")
            metadata = analyzer.get_formatted_metadata(url)
            print(f"   제목: {metadata['title']}")
            print(f"   채널: {metadata['channel_title']}")
            print(f"   재생시간: {metadata['formatted_duration']}")
            print(f"   조회수: {metadata['formatted_view_count']}")
            
            # 음성 분석
            print("🎤 음성 분석 중...")
            audio_data = audio_processor.process_youtube_video(url)
            
            if audio_data and "error" not in audio_data:
                print(f"   ✅ 음성 분석 완료!")
                print(f"   텍스트 길이: {audio_data.get('text_length', 0)}자")
                print(f"   언어: {audio_data.get('language', 'unknown')}")
            else:
                print(f"   ⚠️ 음성 분석 실패 또는 건너뜀")
                audio_data = None
            
            results.append({
                'url': url,
                'video_id': video_id,
                'success': True,
                'metadata': metadata,
                'audio_analyzed': audio_data is not None
            })
            
            print(f"✅ 영상 {i} 분석 완료!")
            
        except Exception as e:
            print(f"❌ 오류 발생: {str(e)}")
            results.append({
                'url': url,
                'video_id': analyzer.extract_video_id(url) if url else None,
                'success': False,
                'error': str(e)
            })
    
    # 결과 요약
    print(f"\n{'='*60}")
    print("📊 분석 결과 요약")
    print(f"{'='*60}")
    print(f"총 영상: {len(urls)}개")
    print(f"성공: {sum(1 for r in results if r.get('success'))}개")
    print(f"실패: {sum(1 for r in results if not r.get('success'))}개")
    print(f"음성 분석 완료: {sum(1 for r in results if r.get('audio_analyzed'))}개")
    
    print("\n🎉 배치 분석 완료!")
    return results

if __name__ == "__main__":
    # 분석할 영상 URL 목록
    test_urls = [
        "https://www.youtube.com/watch?v=7_rae5no0vI",
        "https://www.youtube.com/watch?v=hqPD6lr_ivA",
        "https://www.youtube.com/watch?v=ggPonUHbwpk",
        "https://www.youtube.com/watch?v=2EtBxXrgbK0"
    ]
    
    batch_analyze_videos(test_urls)


