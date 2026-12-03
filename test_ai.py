from dotenv import load_dotenv
load_dotenv()

import ai_service

print("Sending message to Kingstool...")
print("Kingstool says:", ai_service.get_ai_response("test_user", "Hello, who are you?"))