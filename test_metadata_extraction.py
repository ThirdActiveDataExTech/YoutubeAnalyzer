#!/usr/bin/env python3
"""
YouTube 분석기 9종 메타데이터 추출 테스트 스크립트
"""

import os
import json
from typing import Dict, List
from dotenv import load_dotenv
from youtube_analyzer import YouTubeAnalyzer

load_dotenv()

def test_9_metadata_extraction():
    """9종 메타데이터 추출을 테스트합니다."""
    
    # API 키 확인
    api_key = os.getenv('YOUTUBE_API_KEY')
    if not api_key:
        print("❌ YouTube API 키가 설정되지 않았습니다.")
        print("env_example.txt 파일을 참고하여 .env 파일을 생성하세요.")
        return
    
    print("✅ YouTube API 키가 설정되었습니다.\n")
    
    # 테스트용 YouTube 영상 URL 목록 (총 6개)
    test_urls = [
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",  # TC-1-1: Rick Roll
        "https://www.youtube.com/watch?v=WkN_YwkCM2k",  # TC-1-2: 기존 테스트 영상
        "https://www.youtube.com/watch?v=jNQXAC9IVRw",  # TC-1-3: 기존 테스트 영상
        "https://www.youtube.com/watch?v=7_rae5no0vI",  # TC-1-4: 추가 테스트 영상
        "https://www.youtube.com/watch?v=hqPD6lr_ivA",  # TC-1-5: 추가 테스트 영상
        "https://www.youtube.com/watch?v=ggPonUHbwpk",  # TC-1-6: 추가 테스트 영상
    ]
    
    analyzer = YouTubeAnalyzer()
    results = []
    
    print("=" * 80)
    print("YouTube 영상 9종 메타데이터 추출 테스트")
    print("=" * 80)
    print(f"데이터 건수 (m): {len(test_urls)}")
    print(f"추출할 메타데이터 개수 (n): 9\n")
    
    # 각 영상에 대해 메타데이터 추출
    for i, url in enumerate(test_urls, 1):
        print(f"\n[테스트 케이스 TC-1-{i}]")
        print(f"영상 URL: {url}")
        print("-" * 80)
        
        try:
            # 9종 메타데이터 추출
            metadata_9 = analyzer.get_9_metadata_types(url)
            
            # video_id 추출
            video_id = analyzer.extract_video_id(url)
            
            result = {
                'test_case': f'TC-1-{i}',
                'url': url,
                'video_id': video_id,
                'metadata': metadata_9,
                'status': 'success'
            }
            
            # 결과 출력
            print(f"채널명: {metadata_9['channel_name']}")
            print(f"업로드 날짜: {metadata_9['upload_date']}")
            print(f"재생시간: {metadata_9['duration']}")
            print(f"조회수: {metadata_9['view_count']:,}")
            print(f"좋아요: {metadata_9['like_count']:,}")
            print(f"댓글수: {metadata_9['comment_count']:,}")
            print(f"태그: {metadata_9['tags']}")
            print(f"카테고리: {metadata_9['category']}")
            print(f"스마트 요약: {metadata_9['smart_summary'][:100]}..." if len(metadata_9['smart_summary']) > 100 else f"스마트 요약: {metadata_9['smart_summary']}")
            print("✅ 추출 성공!")
            
            results.append(result)
            
        except Exception as e:
            print(f"❌ 오류 발생: {str(e)}")
            results.append({
                'test_case': f'TC-1-{i}',
                'url': url,
                'status': 'error',
                'error': str(e)
            })
    
    # 전체 결과 요약
    print("\n" + "=" * 80)
    print("전체 결과 요약")
    print("=" * 80)
    
    # Hit 수 계산
    m = len(test_urls)
    n = 9  # 전체 메타데이터 개수 (댓글수 포함)
    # 전체 메타데이터
    all_metadata_keys = ['channel_name', 'upload_date', 'duration', 'view_count', 
                         'like_count', 'comment_count', 'tags', 'category', 'smart_summary']
    
    hit_counts = {key: 0 for key in all_metadata_keys}
    total_hits = 0
    
    for result in results:
        if result['status'] == 'success':
            metadata = result['metadata']
            for key in all_metadata_keys:
                if key == 'comment_count':
                    # 댓글수는 hit로 카운트하지만 항상 0
                    hit_counts[key] = 0
                    # total_hits에는 포함하지 않음 (0이므로)
                else:
                    # 숫자 타입의 경우 0이 아닌지 확인, 문자열의 경우 비어있지 않은지 확인
                    value = metadata.get(key)
                    if value is not None:
                        if isinstance(value, (int, float)):
                            if value > 0:
                                hit_counts[key] += 1
                                total_hits += 1
                        elif isinstance(value, str):
                            if value.strip() != '':
                                hit_counts[key] += 1
                                total_hits += 1
                        else:
                            if value:
                                hit_counts[key] += 1
                                total_hits += 1
    
    print(f"\n=== 메타데이터별 Hit 수 ===")
    metadata_labels = {
        'channel_name': '채널명',
        'upload_date': '업로드 날짜',
        'duration': '재생시간',
        'view_count': '조회수',
        'like_count': '좋아요',
        'comment_count': '댓글수',
        'tags': '태그',
        'category': '카테고리',
        'smart_summary': '스마트 요약'
    }
    
    for key in all_metadata_keys:
        hit_count = hit_counts[key]
        accuracy = (hit_count / m) * 100 if m > 0 else 0
        label = metadata_labels[key]
        if key == 'comment_count':
            # 댓글수는 hit로 카운트하지만 항상 0
            print(f"{label}: {hit_count}/{m} ({accuracy:.1f}%) *hit는 0으로 카운트")
        else:
            status = "✅" if accuracy >= 80 else "❌"
            print(f"{label}: {hit_count}/{m} ({accuracy:.1f}%) {status}")
    
    # 전체 정확도 계산 (댓글수 포함, 댓글수는 항상 hit = 0)
    print(f"\n전체 Hit 수: {total_hits}/{m * n}")
    overall_accuracy = (total_hits / (m * n)) * 100 if m * n > 0 else 0
    print(f"전체 정확도: {overall_accuracy:.2f}%")
    
    # 결과를 JSON 파일로 저장
    output_file = 'test_metadata_results.json'
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump({
            'summary': {
                'm': m,
                'n': n,
                'total_hits': total_hits,
                'overall_accuracy': overall_accuracy,
                'hit_counts': hit_counts,
                'note': '댓글수는 hit로 카운트하지만 항상 0'
            },
            'results': results
        }, f, ensure_ascii=False, indent=2)
    
    print(f"\n✅ 테스트 결과가 {output_file} 파일에 저장되었습니다.")
    print("\n🎉 테스트 완료!")

if __name__ == "__main__":
    test_9_metadata_extraction()

