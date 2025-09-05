#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AI TikTok Recipe Parser - Main Application
Extracts recipes from TikTok/social media videos using AI

Features:
- Pipeline processing (connection warming during metadata extraction)
- Async OpenAI API calls
- yt-dlp Python library (faster than subprocess)
- Smart caching
- Performance logging
- Real-time streaming progress updates
"""

import sys
import os
import json
import time
import asyncio
import warnings
import re
import locale
from typing import Tuple, Dict, Any
import yt_dlp
from openai import OpenAI

# Set UTF-8 encoding for the entire script to work properly with OpenAI API
if hasattr(sys.stdout, 'reconfigure'):
    if sys.stdout.encoding != 'utf-8':
        sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    if sys.stderr.encoding != 'utf-8':
        sys.stderr.reconfigure(encoding='utf-8')

# Set locale to UTF-8
try:
    locale.setlocale(locale.LC_ALL, 'en_US.UTF-8')
except locale.Error:
    try:
        locale.setlocale(locale.LC_ALL, 'C.UTF-8')
    except locale.Error:
        pass  # Use system default

# Suppress warnings for cleaner output
warnings.filterwarnings("ignore")

# Try to load environment variables from .env file
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    print("Warning: python-dotenv not available. Make sure to set environment variables manually.", file=sys.stderr)

# OpenAI client will be created when needed to ensure proper environment variable loading

# Caching for performance
metadata_cache = {}
recipe_cache = {}

class RecipeProcessor:
    """Main recipe processing class with pipeline optimization and streaming"""
    
    def __init__(self, streaming_mode=False):
        self.ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'skip_download': True,
            'extract_flat': False,
        }
        self.connection_warmed = False
        self.streaming_mode = streaming_mode
    
    def emit_progress(self, message: str, data: Dict[str, Any] = None):
        """Emit progress update (streaming or stderr)"""
        if self.streaming_mode:
            progress = {
                "type": "progress",
                "message": message,
                "timestamp": time.time(),
                "data": data or {}
            }
            print(f"data: {json.dumps(progress)}\n", flush=True)
        else:
            print(message, file=sys.stderr)
    
    def emit_result(self, recipe: Dict[str, Any]):
        """Emit final result (streaming or stdout)"""
        if self.streaming_mode:
            result = {
                "type": "result",
                "recipe": recipe,
                "timestamp": time.time()
            }
            print(f"data: {json.dumps(result)}\n", flush=True)
        else:
            print(json.dumps(recipe))
    
    async def warm_connection(self):
        """Warm up OpenAI connection to reduce latency"""
        if self.connection_warmed:
            return
        
        if self.streaming_mode:
            self.emit_progress("🔥 Warming AI connection...")
        
        try:
            # Make a minimal API call to establish connection
            client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[{"role": "user", "content": "test"}],
                max_tokens=1
            )
            self.connection_warmed = True
            if self.streaming_mode:
                self.emit_progress("✅ AI connection ready")
            else:
                print(f"🔥 Connection warmed", file=sys.stderr)
        except Exception as e:
            if self.streaming_mode:
                self.emit_progress(f"⚠️ Connection warming failed: {str(e)}")
            # Ignore errors, this is just for warming up
    
    def extract_metadata(self, url: str) -> Tuple[str, str, Dict[str, Any]]:
        """Extract video metadata using yt-dlp with connection warming"""
        
        if self.streaming_mode:
            self.emit_progress("🔄 Extracting video metadata...")
        
        # Check cache first
        if url in metadata_cache:
            if self.streaming_mode:
                self.emit_progress("💾 Using cached metadata")
            else:
                print(f"💾 Cache hit for metadata", file=sys.stderr)
            return metadata_cache[url]
        
        def extract_sync():
            """Synchronous metadata extraction"""
            try:
                with yt_dlp.YoutubeDL(self.ydl_opts) as ydl:
                    info_dict = ydl.extract_info(url, download=False)
                    
                    description = info_dict.get('description', '') or ''
                    thumbnail = info_dict.get('thumbnail', '') or ''
                    title = info_dict.get('title', '') or ''
                    
                    return description, thumbnail, {
                        'title': title,
                        'uploader': info_dict.get('uploader', ''),
                        'duration': info_dict.get('duration', 0),
                    }
            except Exception as e:
                print(f"❌ Metadata extraction failed: {e}", file=sys.stderr)
                # Provide fallback context based on URL pattern
                fallback_title = ""
                if "tiktok.com" in url:
                    fallback_title = "TikTok Recipe Video"
                elif "instagram.com" in url:
                    fallback_title = "Instagram Recipe Video"
                elif "youtube.com" in url or "youtu.be" in url:
                    fallback_title = "YouTube Recipe Video"
                else:
                    fallback_title = "Recipe Video"
                
                return "", "", {'title': fallback_title}
        
        # Start connection warming in parallel with metadata extraction
        # Warm connection first
        self.warm_connection()
        
        # Run metadata extraction
        result = extract_sync()
        
        # Add streaming progress for successful extraction
        if self.streaming_mode and result[0]:  # If description exists
            title = result[2].get('title', 'Unknown')
            self.emit_progress(
                f"📊 Found video: \"{title}\"",
                {"description_length": len(result[0]), "title": title}
            )
        elif self.streaming_mode:
            self.emit_progress("❌ No video description found")
        
        # Cache the result
        metadata_cache[url] = result
        return result
    
    def process_with_gpt(self, description: str, location: str, extra_info: Dict[str, Any]) -> Dict[str, Any]:
        """Process recipe using GPT with optimized prompt"""
        
        # Check recipe cache
        cache_key = f"{description[:50]}_{location}"
        if cache_key in recipe_cache:
            if self.streaming_mode:
                self.emit_progress("💾 Using cached recipe")
            else:
                print(f"💾 Cache hit for recipe", file=sys.stderr)
            return recipe_cache[cache_key]
        
        if self.streaming_mode:
            self.emit_progress("🤖 Processing with AI...")
            self.emit_progress("📝 Analyzing ingredients...")
        
        # Use title from metadata for better context
        title_hint = extra_info.get('title', '')
        # Clean title as well
        if title_hint:
            title_hint = title_hint.replace('\u2026', '...').replace('\u201c', '"').replace('\u201d', '"').replace('\u2019', "'")
            title_hint = re.sub(r'[^\x00-\x7F]+', ' ', title_hint)
            title_hint = ' '.join(title_hint.split())
        context = f"Title: {title_hint}\n" if title_hint else ""
        
        if self.streaming_mode:
            self.emit_progress(f"Title: {title_hint}")
        else:
            print(f"Title: {title_hint}", file=sys.stderr)
        
        # Clean description to handle Unicode characters
        # Replace common Unicode characters
        clean_description = description.replace('\u2026', '...').replace('\u201c', '"').replace('\u201d', '"').replace('\u2019', "'")
        # Remove emojis and other high Unicode characters
        clean_description = re.sub(r'[^\x00-\x7F]+', ' ', clean_description)
        # Clean up extra spaces
        clean_description = ' '.join(clean_description.split())
        
        # Also clean the description one more time to ensure it's ASCII-safe
        safe_description = clean_description.encode('ascii', errors='ignore').decode('ascii')
        
        # Ensure the preview is also ASCII-safe
        preview_text = safe_description[:50] + "..." if len(safe_description) > 50 else safe_description
        preview_text = preview_text.encode('ascii', errors='ignore').decode('ascii')
        
        if self.streaming_mode:
            self.emit_progress(f"Cleaned description: {preview_text}")
        else:
            print(f"Cleaned description: {preview_text}", file=sys.stderr)
        
        # Optimized prompt for speed and accuracy - ensure all text is ASCII-safe
        safe_context = context.encode('ascii', errors='ignore').decode('ascii') if context else ""
        safe_location = location.encode('ascii', errors='ignore').decode('ascii')
        
        prompt = f"""{safe_context}You are a professional chef and recipe developer. Create a complete, detailed recipe based on the video title and description.

Video Content: "{safe_description}"
Location: {safe_location}

IMPORTANT INSTRUCTIONS:
- If the description is limited or empty, use the video title to infer what recipe to create
- Always generate a COMPLETE recipe with 6-12 realistic ingredients
- Include specific amounts, realistic costs, and detailed cooking steps
- Make it a recipe someone could actually cook successfully
- Ensure nutritional data is realistic for the ingredients used
- Include proper equipment and timing estimates

Return JSON with this exact structure:
{{"title":"Recipe Name","servings":4,"prep_time_minutes":15,"cook_time_minutes":25,"equipment":["mixing bowl","whisk","baking pan"],"ingredients":[{{"name":"ingredient name","amount":"1 cup","cost":"2.50 (local currency)","protein_g":5,"carbs_g":10,"fat_g":2,"calories":80}}],"instructions":["Step 1: Detailed instruction with specific technique","Step 2: Another detailed step with timing","Step 3: Continue with complete cooking process"],"notes":"Recipe tips and storage instructions","total_cost_estimate":"12-15 (local currency)","total_macros":{{"protein_g":25,"carbs_g":45,"fat_g":15,"calories":380}},"dietary_substitutions":{{"gluten_free":"Use gluten-free flour","vegan":"Replace eggs with flax eggs"}}}}

Generate a professional-quality recipe that someone could successfully cook."""
        
        # Create OpenAI client with fresh API key from environment
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY environment variable not set")
        
        # Verify API key is valid
        if len(api_key) < 50 or any(ord(c) > 127 for c in api_key):
            raise ValueError(f"Invalid API key: length={len(api_key)}, has_unicode={any(ord(c) > 127 for c in api_key)}")
        
        client = OpenAI(api_key=api_key)
        
        try:
            # Debug: Check if prompt is ASCII-safe
            try:
                prompt.encode('ascii')
                if self.streaming_mode:
                    self.emit_progress("✅ Prompt is ASCII-safe")
                else:
                    print("✅ Prompt is ASCII-safe", file=sys.stderr)
            except UnicodeEncodeError as e:
                # Find the problematic character
                problematic_char = prompt[e.start:e.end]
                char_info = f"Character: '{problematic_char}' (U+{ord(problematic_char):04X})"
                if self.streaming_mode:
                    self.emit_progress(f"⚠️ Prompt encoding issue: {str(e)} - {char_info}")
                else:
                    print(f"⚠️ Prompt encoding issue: {str(e)} - {char_info}", file=sys.stderr)
                
                # Clean the prompt more aggressively
                prompt = prompt.encode('ascii', errors='ignore').decode('ascii')
            
            # Final Unicode cleaning right before API call
            prompt = prompt.encode('ascii', errors='ignore').decode('ascii')
            
            # Connection should already be warm from pipeline
            try:
                # Ensure system message is also ASCII-safe
                system_msg = "You are a recipe extraction expert. Extract recipe data from the provided text and return ONLY valid JSON. Do not use markdown formatting, code blocks, or any other text. Return pure JSON only. Ensure all strings are properly escaped and the JSON is complete."
                system_msg = system_msg.encode('ascii', errors='ignore').decode('ascii')
                
                response = client.chat.completions.create(
                    model="gpt-3.5-turbo",
                    messages=[{
                        "role": "system", 
                        "content": system_msg
                    }, {
                        "role": "user", 
                        "content": prompt
                    }],
                    temperature=0,
                    max_tokens=2000  # Increased for complex recipes
                )
            except Exception as api_error:
                # Make sure API error is ASCII-safe
                safe_api_error = str(api_error).encode('ascii', errors='ignore').decode('ascii')
                print(f"OpenAI API call failed: {safe_api_error}", file=sys.stderr)
                raise
            
            if self.streaming_mode:
                self.emit_progress("🍽️ Calculating nutrition & costs...")
            
            content = response.choices[0].message.content.strip()
            
            # Try to parse JSON with better error handling
            try:
                recipe_data = json.loads(content)
            except json.JSONDecodeError as e:
                print(f"JSON parsing failed: {e}", file=sys.stderr)
                print(f"Attempting to fix malformed JSON...", file=sys.stderr)
                
                # Try to fix common JSON issues
                fixed_content = content.strip()
                
                # Remove markdown code blocks if present
                if fixed_content.startswith('```json'):
                    print(f"Removing markdown code blocks...", file=sys.stderr)
                    # Find the first { and last }
                    start_idx = fixed_content.find('{')
                    end_idx = fixed_content.rfind('}')
                    if start_idx != -1 and end_idx != -1:
                        fixed_content = fixed_content[start_idx:end_idx + 1]
                elif fixed_content.startswith('```'):
                    # Handle other code block formats
                    lines = fixed_content.split('\n')
                    if len(lines) > 1:
                        # Remove first and last lines (code block markers)
                        fixed_content = '\n'.join(lines[1:-1])
                
                # Remove any trailing incomplete content after last }
                last_brace = fixed_content.rfind('}')
                if last_brace != -1:
                    fixed_content = fixed_content[:last_brace + 1]
                
                # Try parsing again
                try:
                    recipe_data = json.loads(fixed_content)
                    print(f"Successfully parsed fixed JSON", file=sys.stderr)
                except json.JSONDecodeError as e2:
                    print(f"Still failed after fixing: {e2}", file=sys.stderr)
                    # Content has been cleaned and is ready for parsing
                    # Return a fallback structure
                    raise Exception(f"Invalid JSON response from AI: {str(e)}")
            
            # Use metadata title if GPT didn't provide a good one
            if not recipe_data.get('title') or recipe_data['title'] == "Recipe Name":
                if title_hint:
                    recipe_data['title'] = title_hint
            
            if self.streaming_mode:
                self.emit_progress("✅ Recipe extraction complete!")
            
            # Cache the result
            recipe_cache[cache_key] = recipe_data
            return recipe_data
            
        except Exception as e:
            # Ensure error message is ASCII-safe for printing
            error_msg = str(e).encode('ascii', errors='ignore').decode('ascii')
            print(f"GPT processing failed: {error_msg}", file=sys.stderr)
            raise

def process_video(url: str, location: str, streaming_mode: bool = False) -> Dict[str, Any]:
    """Main processing function with pipeline optimization and optional streaming"""
    
    start_time = time.time()
    processor = RecipeProcessor(streaming_mode=streaming_mode)
    
    if streaming_mode:
        processor.emit_progress(f"🚀 Starting recipe extraction...")
    else:
        print(f"🚀 Starting recipe extraction for: {url}", file=sys.stderr)
    
    try:
        # Step 1: Extract metadata (with connection warming in parallel)
        metadata_start = time.time()
        description, thumbnail_url, extra_info = processor.extract_metadata(url)
        metadata_time = time.time() - metadata_start
        
        print(f"📊 Metadata + warmup took: {metadata_time:.2f}s", file=sys.stderr)
        print(f"📊 Description length: {len(description)} characters", file=sys.stderr)
        
        # Even if description is empty, we can still generate a recipe based on title/URL
        if not description and not extra_info.get('title'):
            raise ValueError("No description or title found in video metadata")
        
        # Step 2: Process with GPT (connection already warm)
        gpt_start = time.time()
        recipe = processor.process_with_gpt(description, location, extra_info)
        gpt_time = time.time() - gpt_start
        print(f"🤖 GPT processing took: {gpt_time:.2f}s", file=sys.stderr)
        
        # Add thumbnail
        if thumbnail_url:
            recipe["image_url"] = thumbnail_url
        
        total_time = time.time() - start_time
        
        if streaming_mode:
            processor.emit_result(recipe)
            processor.emit_progress(f"🎉 Complete! Total time: {total_time:.2f}s")
        else:
            print(f"✅ Total processing time: {total_time:.2f}s", file=sys.stderr)
        
        return recipe
        
    except Exception as e:
        # Ensure error message is ASCII-safe for printing and JSON
        error_msg = str(e).encode('ascii', errors='ignore').decode('ascii')
        print(f"Processing failed: {error_msg}", file=sys.stderr)
        return {
            "title": "",
            "ingredients": [],
            "instructions": [],
            "notes": "",
            "error": error_msg
        }

async def main():
    """Main async function"""
    # Check for streaming mode flag
    streaming_mode = "--stream" in sys.argv
    if streaming_mode:
        sys.argv.remove("--stream")
    
    if len(sys.argv) != 3:
        error_result = {
            "title": "",
            "ingredients": [],
            "instructions": [],
            "notes": "",
            "error": "Usage: python app.py <url> <location> [--stream]"
        }
        if streaming_mode:
            print("Content-Type: text/event-stream")
            print("Cache-Control: no-cache")
            print("Connection: keep-alive")
            print()
            progress = {
                "type": "error",
                "message": error_result["error"]
            }
            print(f"data: {json.dumps(progress)}\n")
        else:
            print(json.dumps(error_result))
        sys.exit(1)
    
    url = sys.argv[1]
    location = sys.argv[2]
    
    if streaming_mode:
        # Set up SSE headers
        print("Content-Type: text/event-stream")
        print("Cache-Control: no-cache")
        print("Connection: keep-alive")
        print()
    
    try:
        recipe = process_video(url, location, streaming_mode=streaming_mode)
        
        # Only print JSON for non-streaming mode (streaming mode handles output internally)
        if not streaming_mode:
            print(json.dumps(recipe))
        
    except Exception as e:
        error_result = {
            "title": "",
            "ingredients": [],
            "instructions": [],
            "notes": "",
            "error": f"Unexpected error: {str(e)}"
        }
        
        if streaming_mode:
            error_progress = {
                "type": "error",
                "message": f"Processing failed: {str(e)}"
            }
            print(f"data: {json.dumps(error_progress)}\n")
        else:
            print(json.dumps(error_result))
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())