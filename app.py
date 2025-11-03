from flask import Flask, render_template, request, jsonify, session
import googlemaps
import json
import google.generativeai as genai
import requests
import speech_recognition as sr
from gtts import gTTS
import tempfile
import base64
import os
from deep_translator import GoogleTranslator
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
from datetime import datetime, timedelta
import random
from collections import Counter

app = Flask(__name__)

SECRET_KEY = os.environ.get('SESSION_SECRET')
if not SECRET_KEY or SECRET_KEY == 'your-secret-key-change-this':
    print("WARNING: Using insecure default secret key! Set SESSION_SECRET environment variable for production.")
    SECRET_KEY = 'dev-secret-key-please-change-in-production'
app.secret_key = SECRET_KEY

GOOGLE_MAPS_API_KEY = os.environ.get('GOOGLE_MAPS_API_KEY', '')
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', '')
OPENWEATHERMAP_API_KEY = os.environ.get('OPENWEATHERMAP_API_KEY', '')

gmaps = None
if GOOGLE_MAPS_API_KEY:
    gmaps = googlemaps.Client(key=GOOGLE_MAPS_API_KEY)
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

recognizer = sr.Recognizer()

languages = {'afrikaans': 'af', 'albanian': 'sq', 'amharic': 'am', 'arabic': 'ar', 'armenian': 'hy', 'assamese': 'as', 'aymara': 'ay', 'azerbaijani': 'az', 'bambara': 'bm', 'basque': 'eu', 'belarusian': 'be', 'bengali': 'bn', 'bhojpuri': 'bho', 'bosnian': 'bs', 'bulgarian': 'bg', 'catalan': 'ca', 'cebuano': 'ceb', 'chichewa': 'ny', 'chinese (simplified)': 'zh-CN', 'chinese (traditional)': 'zh-TW', 'corsican': 'co', 'croatian': 'hr', 'czech': 'cs', 'danish': 'da', 'dhivehi': 'dv', 'dogri': 'doi', 'dutch': 'nl', 'english': 'en', 'esperanto': 'eo', 'estonian': 'et', 'ewe': 'ee', 'filipino': 'tl', 'finnish': 'fi', 'french': 'fr', 'frisian': 'fy', 'galician': 'gl', 'georgian': 'ka', 'german': 'de', 'greek': 'el', 'guarani': 'gn', 'gujarati': 'gu', 'haitian creole': 'ht', 'hausa': 'ha', 'hawaiian': 'haw', 'hebrew': 'iw', 'hindi': 'hi', 'hmong': 'hmn', 'hungarian': 'hu', 'icelandic': 'is', 'igbo': 'ig', 'ilocano': 'ilo', 'indonesian': 'id', 'irish': 'ga', 'italian': 'it', 'japanese': 'ja', 'javanese': 'jw', 'kannada': 'kn', 'kazakh': 'kk', 'khmer': 'km', 'kinyarwanda': 'rw', 'konkani': 'gom', 'korean': 'ko', 'krio': 'kri', 'kurdish (kurmanji)': 'ku', 'kurdish (sorani)': 'ckb', 'kyrgyz': 'ky', 'lao': 'lo', 'latin': 'la', 'latvian': 'lv', 'lingala': 'ln', 'lithuanian': 'lt', 'luganda': 'lg', 'luxembourgish': 'lb', 'macedonian': 'mk', 'maithili': 'mai', 'malagasy': 'mg', 'malay': 'ms', 'malayalam': 'ml', 'maltese': 'mt', 'maori': 'mi', 'marathi': 'mr', 'meiteilon (manipuri)': 'mni-Mtei', 'mizo': 'lus', 'mongolian': 'mn', 'myanmar': 'my', 'nepali': 'ne', 'norwegian': 'no', 'odia (oriya)': 'or', 'oromo': 'om', 'pashto': 'ps', 'persian': 'fa', 'polish': 'pl', 'portuguese': 'pt', 'punjabi': 'pa', 'quechua': 'qu', 'romanian': 'ro', 'russian': 'ru', 'samoan': 'sm', 'sanskrit': 'sa', 'scots gaelic': 'gd', 'sepedi': 'nso', 'serbian': 'sr', 'sesotho': 'st', 'shona': 'sn', 'sindhi': 'sd', 'sinhala': 'si', 'slovak': 'sk', 'slovenian': 'sl', 'somali': 'so', 'spanish': 'es', 'sundanese': 'su', 'swahili': 'sw', 'swedish': 'sv', 'tajik': 'tg', 'tamil': 'ta', 'tatar': 'tt', 'telugu': 'te', 'thai': 'th', 'tigrinya': 'ti', 'tsonga': 'ts', 'turkish': 'tr', 'turkmen': 'tk', 'twi': 'ak', 'ukrainian': 'uk', 'urdu': 'ur', 'uyghur': 'ug', 'uzbek': 'uz', 'vietnamese': 'vi', 'welsh': 'cy', 'xhosa': 'xh', 'yiddish': 'yi', 'yoruba': 'yo', 'zulu': 'zu'}

def translate_text(text, target_language):
    try:
        translator = GoogleTranslator(source='auto', target=target_language)
        return translator.translate(text)
    except Exception as e:
        return text

def fetch_places(location, radius, query):
    if not gmaps:
        return None
    try:
        places_result = gmaps.places_nearby(location, radius=radius, keyword=query)
        return places_result
    except Exception as e:
        return None

def fetch_place_details(place_id):
    if not gmaps:
        return None
    try:
        place_details = gmaps.place(place_id=place_id, fields=['name', 'geometry', 'rating', 'reviews', 'formatted_address', 'formatted_phone_number', 'photo', 'type'])
        return place_details
    except Exception as e:
        return None

def get_lat_lon_from_location(location_name):
    if not gmaps:
        return None
    try:
        geocode_result = gmaps.geocode(location_name)
        if geocode_result:
            lat = geocode_result[0]['geometry']['location']['lat']
            lon = geocode_result[0]['geometry']['location']['lng']
            return (lat, lon)
        else:
            return None
    except Exception as e:
        return None

def get_photo_url(photo_reference):
    return f'https://maps.googleapis.com/maps/api/place/photo?maxwidth=400&photoreference={photo_reference}&key={GOOGLE_MAPS_API_KEY}'

def parse_user_input(user_input, last_location=None):
    if not GEMINI_API_KEY:
        return user_input, ["restaurant"]
    try:
        model = genai.GenerativeModel('gemini-2.0-flash-lite')
        prompt = f"""
        Parse the following user input and extract the location and place types:
        User input: "{user_input}"
        Last known location: "{last_location}"
        
        Return the result in the following format:
        Location: [extracted location]
        Place Types: [comma-separated list of extracted place types]

        If specific place types are not mentioned, default to "restaurant".
        Valid place types are: restaurant, hospital, shop, petrol pump, atm, pharmacy, clothing, supermarket, college, school, bus station, railway station, metro station, airport, beach, park, garden, temple, church, mosque, pub, tourist spot.
        
        Please correct any spelling mistakes or interpret variations.
        Be flexible in understanding the user's intent, even if they use non-standard terms or make spelling errors.
        
        If no location is specified in the user input, use the last known location.
        """
        
        response = model.generate_content(prompt)
        parsed_text = response.text
        
        location = ""
        place_types = ["restaurant"]
        
        for line in parsed_text.split('\n'):
            if line.startswith("Location:"):
                location = line.split(":")[1].strip()
            elif line.startswith("Place Types:"):
                place_types = [pt.strip().lower() for pt in line.split(":")[1].strip().split(",")]
        
        if not location and last_location:
            location = last_location
        
        return location, place_types
    except Exception as e:
        return user_input, ["restaurant"]

def summarize_reviews(reviews, place_type, max_words=50):
    if not reviews:
        return "No reviews available."
    
    all_text = " ".join([review['text'] for review in reviews if 'text' in review])
    
    if not all_text or not GEMINI_API_KEY:
        return "No reviews available."
    
    try:
        model = genai.GenerativeModel('gemini-2.0-flash-lite')
        summary_prompt = f"""
        Summarize the following {place_type} reviews in about {max_words} words. 
        Highlight the main points, both positive and negative, mentioned by multiple reviewers.
        Focus on aspects relevant to this type of place.
        
        Provide a concise summary without using headers like "Positive:" or "Negative:".
        Instead, use phrases like "Positives include..." and "However, some negatives mentioned are...".
        
        If there are no relevant reviews or not enough information to provide a meaningful summary, 
        respond with 'No reviews available.'

        Reviews:
        {all_text}
        
        Summary:
        """
        summary_response = model.generate_content(summary_prompt)
        summary = summary_response.text.strip()
        
        check_prompt = f"""
        Analyze the following summary and determine if it essentially indicates that no reviews are available or that there's not enough information to provide a meaningful summary.
        Summary: "{summary}"
        
        Respond with ONLY "True" if the summary indicates no reviews or lack of information, and "False" otherwise.
        """
        
        check_response = model.generate_content(check_prompt)
        no_reviews_indicated = check_response.text.strip().lower() == "true"
        
        if no_reviews_indicated:
            return "No reviews available."
        else:
            return summary 
    except Exception as e:
        return "No reviews available."

def suggest_related_places(place_type, location):
    if not GEMINI_API_KEY:
        return "AI suggestions are not available. Please configure GEMINI_API_KEY."
    try:
        model = genai.GenerativeModel('gemini-2.0-flash-lite')
        prompt = f"""
        Given a user is interested in {place_type}s in {location}, suggest 5 related places or activities they might also be interested in.
        Consider the following:
        1. Complementary activities or places
        2. Nearby attractions or points of interest
        3. Time of day appropriate suggestions
        4. Local specialties or unique experiences
        5. Popular combinations or pairings

        Format the response as a bulleted list with brief explanations.
        """
        
        response = model.generate_content(prompt)
        suggestions = response.text.strip()
        return suggestions
    except Exception as e:
        return "Unable to generate suggestions at this time."

def text_to_speech_base64(text, lang='en'):
    try:
        tts = gTTS(text=text, lang=lang)
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as temp_audio:
            tts.save(temp_audio.name)
            with open(temp_audio.name, "rb") as audio_file:
                audio_base64 = base64.b64encode(audio_file.read()).decode()
            os.unlink(temp_audio.name)
            return audio_base64
    except Exception as e:
        return None

def get_weather_data(lat, lon):
    try:
        url = f"http://api.openweathermap.org/data/2.5/weather?lat={lat}&lon={lon}&appid={OPENWEATHERMAP_API_KEY}&units=metric"
        response = requests.get(url)
        if response.status_code == 200:
            data = response.json()
            weather_text = f"The weather in {data['name']} is currently {data['main']['temp']} degrees Celsius with {data['weather'][0]['description']}."
            audio_base64 = text_to_speech_base64(weather_text)
            data['audio_base64'] = audio_base64
            return data
        else:
            return None
    except Exception as e:
        return None

def generate_trip_itinerary(location, num_days):
    if not GEMINI_API_KEY:
        return None
    try:
        model = genai.GenerativeModel('gemini-2.0-flash-lite')
        prompt = f"""
        Create a detailed {num_days}-day trip itinerary for {location}.
        For each day, provide:
        1. Morning activity (with description and why it's interesting)
        2. Afternoon activity (with description and why it's interesting)
        3. Evening activity (with description and why it's interesting)
        4. Restaurant recommendation (with cuisine type, name, and description)

        IMPORTANT: Return ONLY valid JSON without any markdown formatting or explanation. Use this exact structure:
        {{
            "Day 1": {{
                "morning": {{"activity": "...", "description": "...", "why_interesting": "..."}},
                "afternoon": {{"activity": "...", "description": "...", "why_interesting": "..."}},
                "evening": {{"activity": "...", "description": "...", "why_interesting": "..."}},
                "restaurant": {{"name": "...", "cuisine": "...", "description": "..."}}
            }},
            ...
        }}
        """
        
        response = model.generate_content(prompt)
        itinerary_text = response.text.strip()
        
        if itinerary_text.startswith("```json"):
            itinerary_text = itinerary_text[7:]
        elif itinerary_text.startswith("```"):
            itinerary_text = itinerary_text[3:]
        if itinerary_text.endswith("```"):
            itinerary_text = itinerary_text[:-3]
        
        itinerary_text = itinerary_text.strip()
        
        try:
            itinerary = json.loads(itinerary_text)
            
            if not isinstance(itinerary, dict):
                return None
            
            for day_key in itinerary:
                if 'morning' not in itinerary[day_key] or 'afternoon' not in itinerary[day_key]:
                    return None
            
            return itinerary
        except json.JSONDecodeError as je:
            print(f"JSON parsing error in itinerary: {je}")
            print(f"Raw text: {itinerary_text[:200]}...")
            return None
    except Exception as e:
        print(f"Error generating itinerary: {e}")
        return None

def generate_visualizations(places, place_types):
    """Generate visualization data for places"""
    visualizations = {}
    
    rating_distribution = []
    
    for place in places:
        if 'result' in place:
            place_info = place['result']
            
            rating = place_info.get('rating')
            if rating:
                rating_distribution.append({
                    'name': place_info.get('name', 'Unknown')[:20],
                    'rating': rating
                })
    
    # Generate rating distribution only
    if rating_distribution:
        visualizations['ratings'] = sorted(rating_distribution, key=lambda x: x['rating'], reverse=True)[:10]
    
    return visualizations

@app.route('/')
def index():
    if 'chat_history' not in session:
        session['chat_history'] = []
    if 'last_location' not in session:
        session['last_location'] = None
    if 'trip_itinerary' not in session:
        session['trip_itinerary'] = {}
    
    return render_template('index.html', languages=languages, google_maps_api_key=GOOGLE_MAPS_API_KEY)

@app.route('/search', methods=['POST'])
def search():
    try:
        if not GOOGLE_MAPS_API_KEY:
            return jsonify({'error': 'Google Maps API key is not configured. Please add GOOGLE_MAPS_API_KEY to your environment secrets to use location search features.'}), 503
        
        data = request.json
        user_input = data.get('query', '')
        radius = int(data.get('radius', 5000))
        target_language = data.get('language', 'en')
        
        last_location = session.get('last_location')
        
        location, place_types = parse_user_input(user_input, last_location)
        
        if not location:
            return jsonify({'error': 'Could not parse location from input'}), 400
        
        user_location = get_lat_lon_from_location(location)
        
        if not user_location:
            return jsonify({'error': 'Location not found'}), 404
        
        session['last_location'] = location
        
        places_results = []
        for place_type in place_types:
            result = fetch_places(user_location, radius, place_type)
            if result and 'results' in result:
                places_results.extend(result['results'][:5])
        
        place_details_list = []
        for place in places_results[:10]:
            details = fetch_place_details(place['place_id'])
            if details:
                place_details_list.append(details)
        
        weather_data = get_weather_data(user_location[0], user_location[1])
        
        suggestions = suggest_related_places(', '.join(place_types), location)
        
        # Generate visualizations
        visualizations = generate_visualizations(place_details_list, place_types)
        
        search_data = {
            'location': location,
            'place_types': place_types,
            'user_location': user_location,
            'places': place_details_list,
            'weather': weather_data,
            'suggestions': suggestions,
            'target_language': target_language,
            'visualizations': visualizations
        }
        
        chat_history = session.get('chat_history', [])
        chat_history.append({
            'query': user_input,
            'location': location,
            'timestamp': datetime.now().isoformat(),
            'place_count': len(place_details_list)
        })
        session['chat_history'] = chat_history[-20:]
        
        processed_places = []
        for place in place_details_list:
            if 'result' in place:
                place_info = place['result']
                reviews = place_info.get('reviews', [])
                summary = summarize_reviews(reviews, ', '.join(place_types))
                
                photo_url = None
                if 'photos' in place_info and len(place_info['photos']) > 0:
                    photo_url = get_photo_url(place_info['photos'][0]['photo_reference'])
                
                processed_place = {
                    'name': place_info.get('name', 'Unknown'),
                    'rating': place_info.get('rating', 'N/A'),
                    'address': place_info.get('formatted_address', 'N/A'),
                    'phone': place_info.get('formatted_phone_number', 'N/A'),
                    'photo_url': photo_url,
                    'reviews_summary': summary,
                    'location': {
                        'lat': place_info['geometry']['location']['lat'],
                        'lng': place_info['geometry']['location']['lng']
                    }
                }
                
                if target_language != 'en':
                    processed_place['name'] = translate_text(processed_place['name'], target_language)
                    processed_place['address'] = translate_text(processed_place['address'], target_language)
                    processed_place['reviews_summary'] = translate_text(processed_place['reviews_summary'], target_language)
                
                processed_places.append(processed_place)
        
        if target_language != 'en' and suggestions:
            suggestions = translate_text(suggestions, target_language)
        
        return jsonify({
            'success': True,
            'location': location,
            'user_location': user_location,
            'places': processed_places,
            'weather': weather_data,
            'suggestions': suggestions,
            'place_types': place_types,
            'visualizations': visualizations
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/generate_itinerary', methods=['POST'])
def generate_itinerary():
    try:
        if not GEMINI_API_KEY:
            return jsonify({'error': 'Gemini API key is not configured. Please add GEMINI_API_KEY to your environment secrets to use AI-powered itinerary generation.'}), 503
        
        data = request.json
        location = data.get('location', '')
        num_days = int(data.get('num_days', 3))
        
        if not location:
            return jsonify({'error': 'Location is required'}), 400
        
        itinerary = generate_trip_itinerary(location, num_days)
        
        if not itinerary:
            return jsonify({'error': 'Failed to generate itinerary. The AI response was malformed. Please try again.'}), 500
        
        session['trip_itinerary'] = itinerary
        
        return jsonify({
            'success': True,
            'itinerary': itinerary,
            'location': location
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/translate', methods=['POST'])
def translate():
    try:
        data = request.json
        text = data.get('text', '')
        target_language = data.get('language', 'en')
        
        translated = translate_text(text, target_language)
        
        return jsonify({
            'success': True,
            'translated_text': translated
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/get_chat_history', methods=['GET'])
def get_chat_history():
    chat_history = session.get('chat_history', [])
    return jsonify({'chat_history': chat_history})

@app.route('/clear_chat_history', methods=['POST'])
def clear_chat_history():
    session['chat_history'] = []
    return jsonify({'success': True})

@app.route('/text_to_speech', methods=['POST'])
def text_to_speech():
    try:
        data = request.json
        text = data.get('text', '')
        lang = data.get('lang', 'en')
        
        if not text:
            return jsonify({'error': 'No text provided'}), 400
        
        # Limit text length to avoid very long audio files
        if len(text) > 500:
            text = text[:500] + "..."
        
        print(f"Generating TTS for text: {text[:50]}... in language: {lang}")
        
        # Generate speech
        tts = gTTS(text=text, lang=lang, slow=False)
        
        # Save to temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as temp_audio:
            temp_file_path = temp_audio.name
            tts.save(temp_file_path)
        
        # Read the file and encode to base64
        try:
            with open(temp_file_path, "rb") as audio_file:
                audio_data = audio_file.read()
                audio_base64 = base64.b64encode(audio_data).decode('utf-8')
        finally:
            # Clean up temporary file
            if os.path.exists(temp_file_path):
                os.unlink(temp_file_path)
        
        print(f"TTS generated successfully, audio size: {len(audio_base64)} bytes")
        
        return jsonify({
            'success': True,
            'audio': audio_base64
        })
    
    except Exception as e:
        print(f"Text-to-speech error: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'Failed to generate audio: {str(e)}'}), 500

@app.route('/explore_correlations', methods=['POST'])
def explore_correlations():
    try:
        if not GEMINI_API_KEY:
            return jsonify({'error': 'Gemini API key is not configured. Please add GEMINI_API_KEY to your environment secrets to use AI-powered suggestions.'}), 503
        
        data = request.json
        correlation_type = data.get('type', '')
        place_types = data.get('place_types', [])
        location = data.get('location', '')
        
        model = genai.GenerativeModel('gemini-2.0-flash-lite')
        correlation_prompt = f"""
        Based on the user's interest in {', '.join(place_types)} in {location}, and their request to "{correlation_type}",
        provide a detailed response with 3-5 suggestions. Each suggestion should include:
        1. Name of the place or activity
        2. Brief description
        3. Why it's relevant or interesting
        4. Any additional tips or information

        Format the response as a numbered list with clear sections for each suggestion.
        """
        
        correlation_response = model.generate_content(correlation_prompt)
        correlation_suggestions = correlation_response.text.strip()
        
        return jsonify({
            'success': True,
            'suggestions': correlation_suggestions
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)