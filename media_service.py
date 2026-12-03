import os
import time
import requests
from dotenv import load_dotenv

load_dotenv()

AGNES_KEY = os.getenv("AGNES_API_KEY")
POLLINATIONS_KEY = os.getenv("POLLINATIONS_API_KEY")

def generate_image(prompt: str) -> dict:
    """Generate an image using Agnes Image 2.5 Flash (free)."""
    url = "https://apihub.agnes-ai.com/v1/images/generations"
    headers = {
        "Authorization": f"Bearer {AGNES_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": "agnes-image-2.5-flash",
        "prompt": prompt,
        "size": "1K",
        "extra_body": {"response_format": "url"}
    }
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=120)
        if response.status_code != 200:
            return {"success": False, "error": "Image generation is temporarily unavailable. Please try again."}
        data = response.json()
        return {"success": True, "url": data["data"][0]["url"]}
    except Exception as e:
        return {"success": False, "error": "Network error during image generation."}

def generate_video(prompt: str, seconds: str = "5") -> dict:
    """Generate video with Agnes; on 503, fall back to Pollinations."""
    
    # --- 1. Try Agnes ---
    agnes_url = "https://apihub.agnes-ai.com/v1/videos"
    agnes_headers = {
        "Authorization": f"Bearer {AGNES_KEY}",
        "Content-Type": "application/json"
    }
    agnes_payload = {
        "model": "agnes-video-2.5-flash",
        "prompt": prompt,
        "mode": "text",
        "seconds": seconds,
        "size": "720P",
        "aspect_ratio": "16:9"
    }
    
    try:
        print("Trying Agnes Video...")
        resp = requests.post(agnes_url, json=agnes_payload, headers=agnes_headers, timeout=30)
        
        # If Agnes is full (503), fall back to Pollinations
        if resp.status_code == 503:
            print("Agnes queue full. Switching to Pollinations fallback...")
            return _generate_video_pollinations(prompt)
            
        if resp.status_code != 200:
            print(f"Agnes API Error: {resp.text}")
            return _generate_video_pollinations(prompt) # Try fallback anyway
            
        task_data = resp.json()
        video_id = task_data.get("video_id") or task_data.get("id")
        if not video_id:
            return _generate_video_pollinations(prompt)
            
        # Poll for Agnes completion
        status_url = "https://apihub.agnes-ai.com/agnesapi"
        params = {"video_id": video_id, "model_name": "agnes-video-2.5-flash"}
        
        for _ in range(60):
            time.sleep(2)
            status_resp = requests.get(status_url, params=params, headers=agnes_headers, timeout=30)
            status_data = status_resp.json()
            if status_data.get("status") == "completed":
                return {"success": True, "url": status_data.get("url")}
            elif status_data.get("status") == "failed":
                print("Agnes generation failed. Trying Pollinations...")
                return _generate_video_pollinations(prompt)
                
        print("Agnes timed out. Trying Pollinations...")
        return _generate_video_pollinations(prompt)
        
    except Exception as e:
        print(f"Agnes request failed: {e}. Trying Pollinations...")
        return _generate_video_pollinations(prompt)

def _generate_video_pollinations(prompt: str) -> dict:
    """Fallback: generate video via Pollinations.ai using the FREE seedance model."""
    print("Trying Pollinations Fallback...")
    url = f"https://gen.pollinations.ai/image/{requests.utils.quote(prompt)}"
    params = {
        "model": "seedance",      # Changed from 'veo' to the free 'seedance' model
        "duration": 4,            
        "aspectRatio": "16:9"
    }
    headers = {}
    if POLLINATIONS_KEY:
        headers["Authorization"] = f"Bearer {POLLINATIONS_KEY}"
    
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=120)
        
        if resp.status_code != 200:
            print(f"Pollinations Error: {resp.text}")
            # If Pollinations also fails, return a friendly user-facing message
            return {"success": False, "error": "Video generation is currently very busy. Please try again in a few minutes or generate an image instead."}
        
        # Save the returned MP4
        os.makedirs("static/videos", exist_ok=True)
        filename = f"video_{int(time.time())}.mp4"
        filepath = os.path.join("static/videos", filename)
        
        with open(filepath, "wb") as f:
            f.write(resp.content)
        
        return {"success": True, "url": f"/static/videos/{filename}"}
        
    except Exception as e:
        return {"success": False, "error": "Video generation is currently unavailable. Please try again later."}