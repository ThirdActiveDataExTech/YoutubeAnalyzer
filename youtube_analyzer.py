import re
import os
from typing import Dict, Optional
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from dotenv import load_dotenv

load_dotenv()

class YouTubeAnalyzer:
    def __init__(self):
        self.api_key = os.getenv('YOUTUBE_API_KEY')
        if not self.api_key:
            raise ValueError("YouTube API 키가 설정되지 않았습니다. .env 파일을 확인해주세요.")
        
        # YouTube API 클라이언트 생성
        self.youtube = build('youtube', 'v3', developerKey=self.api_key, cache_discovery=False)
    
    def extract_video_id(self, url: str) -> Optional[str]:
        """YouTube URL에서 비디오 ID를 추출합니다."""
        patterns = [
            r'(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/)([^&\n?#]+)',
            r'youtube\.com\/v\/([^&\n?#]+)',
            r'youtube\.com\/watch\?.*v=([^&\n?#]+)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        
        return None
    
    def get_video_metadata(self, url: str) -> Dict:
        """YouTube 영상의 메타데이터를 가져옵니다."""
        video_id = self.extract_video_id(url)
        if not video_id:
            raise ValueError("유효하지 않은 YouTube URL입니다.")
        
        try:
            # 비디오 정보 가져오기
            video_response = self.youtube.videos().list(
                part='snippet,statistics,contentDetails',
                id=video_id
            ).execute()
            
            if not video_response['items']:
                raise ValueError("영상을 찾을 수 없습니다.")
            
            video_data = video_response['items'][0]
            snippet = video_data['snippet']
            statistics = video_data.get('statistics', {})
            content_details = video_data.get('contentDetails', {})
            
            # 댓글 수 가져오기 (별도 API 호출 필요)
            try:
                comment_response = self.youtube.commentThreads().list(
                    part='snippet',
                    videoId=video_id,
                    maxResults=1
                ).execute()
                comment_count = comment_response.get('pageInfo', {}).get('totalResults', 0)
            except HttpError:
                # 댓글이 비활성화된 경우
                comment_count = 0
            
            metadata = {
                'video_id': video_id,
                'title': snippet.get('title', '제목 없음'),
                'description': snippet.get('description', '설명 없음'),
                'channel_title': snippet.get('channelTitle', '채널명 없음'),
                'published_at': snippet.get('publishedAt', ''),
                'duration': content_details.get('duration', ''),
                'view_count': int(statistics.get('viewCount', 0)),
                'like_count': int(statistics.get('likeCount', 0)),
                'comment_count': comment_count,
                'thumbnail_url': snippet.get('thumbnails', {}).get('high', {}).get('url', ''),
                'tags': snippet.get('tags', []),
                'category_id': snippet.get('categoryId', ''),
                'default_language': snippet.get('defaultLanguage', ''),
                'default_audio_language': snippet.get('defaultAudioLanguage', ''),
                'url': f"https://www.youtube.com/watch?v={video_id}",
                'embed_url': f"https://www.youtube.com/embed/{video_id}"
            }
            
            return metadata
            
        except HttpError as e:
            if e.resp.status == 403:
                raise ValueError("API 할당량이 초과되었거나 API 키가 유효하지 않습니다.")
            elif e.resp.status == 404:
                raise ValueError("영상을 찾을 수 없습니다.")
            else:
                raise ValueError(f"YouTube API 오류: {e}")
    
    def format_duration(self, duration: str) -> str:
        """ISO 8601 duration 형식을 읽기 쉬운 형태로 변환합니다."""
        if not duration:
            return "알 수 없음"
        
        # PT1H2M10S -> 1시간 2분 10초
        duration = duration.replace('PT', '')
        
        hours = 0
        minutes = 0
        seconds = 0
        
        if 'H' in duration:
            hours = int(duration.split('H')[0])
            duration = duration.split('H')[1]
        
        if 'M' in duration:
            minutes = int(duration.split('M')[0])
            duration = duration.split('M')[1]
        
        if 'S' in duration:
            seconds = int(duration.split('S')[0])
        
        result = []
        if hours > 0:
            result.append(f"{hours}시간")
        if minutes > 0:
            result.append(f"{minutes}분")
        if seconds > 0 or (hours == 0 and minutes == 0):
            result.append(f"{seconds}초")
        
        return ' '.join(result)
    
    def format_number(self, num: int) -> str:
        """숫자를 읽기 쉬운 형태로 변환합니다."""
        if num >= 1000000000:
            return f"{num/1000000000:.1f}십억"
        elif num >= 100000000:
            return f"{num/100000000:.1f}억"
        elif num >= 10000:
            return f"{num/10000:.1f}만"
        else:
            return f"{num:,}"
    
    def get_formatted_metadata(self, url: str) -> Dict:
        """포맷된 메타데이터를 반환합니다."""
        metadata = self.get_video_metadata(url)
        
        # 포맷팅 적용
        formatted_metadata = {
            **metadata,
            'formatted_duration': self.format_duration(metadata['duration']),
            'formatted_view_count': self.format_number(metadata['view_count']),
            'formatted_like_count': self.format_number(metadata['like_count']),
            'formatted_comment_count': self.format_number(metadata['comment_count']),
            'formatted_published_at': metadata['published_at'][:10] if metadata['published_at'] else '알 수 없음'
        }
        
        return formatted_metadata
    
    def generate_smart_summary(self, title: str, description: str, max_length: int = 200) -> str:
        """
        제목과 설명을 기반으로 스마트 요약을 생성합니다.
        
        Args:
            title: 영상 제목
            description: 영상 설명
            max_length: 최대 요약 길이
            
        Returns:
            str: 스마트 요약 텍스트
        """
        # 설명이 있으면 앞부분을 요약으로 사용
        if description and len(description.strip()) > 0:
            # 설명의 첫 부분을 요약으로 사용 (너무 길면 자름)
            summary = description.strip()
            if len(summary) > max_length:
                # 문장 단위로 자르기
                sentences = summary.split('.')
                summary = ''
                for sentence in sentences:
                    if len(summary + sentence + '.') <= max_length:
                        summary += sentence + '.'
                    else:
                        break
                if not summary:
                    summary = description[:max_length] + '...'
            return summary
        else:
            # 설명이 없으면 제목을 요약으로 사용
            return title if title else ''
    
    def get_9_metadata_types(self, url: str) -> Dict:
        """
        9종 메타데이터를 추출합니다.
        
        Returns:
            Dict: 9종 메타데이터 딕셔너리
            - channel_name: 채널명
            - upload_date: 업로드 날짜
            - duration: 재생시간
            - view_count: 조회수
            - like_count: 좋아요
            - comment_count: 댓글수
            - tags: 태그
            - category: 카테고리
            - smart_summary: 스마트 요약
        """
        metadata = self.get_video_metadata(url)
        
        # 업로드 날짜 포맷팅 (YYYY-MM-DD)
        published_at = metadata.get('published_at', '')
        upload_date = published_at[:10] if published_at else ''
        
        # 재생시간 포맷팅
        duration = self.format_duration(metadata.get('duration', ''))
        
        # 태그를 문자열로 변환 (쉼표로 구분)
        tags = metadata.get('tags', [])
        tags_str = ', '.join(tags) if tags else ''
        
        # 카테고리 ID를 카테고리명으로 변환 (간단한 매핑)
        category_id = metadata.get('category_id', '')
        category_map = {
            '1': '영화 및 애니메이션',
            '2': '자동차',
            '10': '음악',
            '15': '애완동물 및 동물',
            '17': '스포츠',
            '19': '여행 및 이벤트',
            '20': '게임',
            '22': '사람 및 블로그',
            '23': '코미디',
            '24': '엔터테인먼트',
            '25': '뉴스 및 정치',
            '26': '노하우 및 스타일',
            '27': '교육',
            '28': '과학 및 기술',
        }
        category = category_map.get(category_id, f'카테고리 {category_id}' if category_id else '')
        
        # 스마트 요약 생성
        smart_summary = self.generate_smart_summary(
            metadata.get('title', ''),
            metadata.get('description', '')
        )
        
        return {
            'channel_name': metadata.get('channel_title', ''),
            'upload_date': upload_date,
            'duration': duration,
            'view_count': metadata.get('view_count', 0),
            'like_count': metadata.get('like_count', 0),
            'comment_count': metadata.get('comment_count', 0),
            'tags': tags_str,
            'category': category,
            'smart_summary': smart_summary
        }