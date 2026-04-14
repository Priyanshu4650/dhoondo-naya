import requests
import json
from typing import Dict, List, Optional, Generator

class OllamaClient:
    def __init__(self, base_url: str = "http://localhost:11434"):
        """
        Initialize Ollama client for Qwen-3 model
        
        Args:
            base_url: Base URL for Ollama API (default: http://localhost:11434)
        """
        self.base_url = base_url.rstrip('/')
        self.model = "llama3.2:1b"
        
    def generate(self, prompt: str, stream: bool = False, **kwargs) -> Dict:
        """
        Generate text using Qwen-3 model
        
        Args:
            prompt: Input text prompt
            stream: Whether to stream the response
            **kwargs: Additional parameters (temperature, max_tokens, etc.)
        
        Returns:
            Response dictionary or generator if streaming
        """
        url = f"{self.base_url}/api/generate"
        
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": stream,
            **kwargs
        }
        
        response = requests.post(url, json=payload, stream=stream)
        response.raise_for_status()
        
        if stream:
            return self._stream_response(response)
        else:
            return response.json()
    
    def chat(self, messages: List[Dict[str, str]], stream: bool = False, **kwargs) -> Dict:
        """
        Chat with Qwen-3 model using conversation format
        
        Args:
            messages: List of message dictionaries with 'role' and 'content'
            stream: Whether to stream the response
            **kwargs: Additional parameters
        
        Returns:
            Response dictionary or generator if streaming
        """
        url = f"{self.base_url}/api/chat"
        
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": stream,
            **kwargs
        }
        
        response = requests.post(url, json=payload, stream=stream)
        response.raise_for_status()
        
        if stream:
            return self._stream_response(response)
        else:
            return response.json()
    
    def _stream_response(self, response) -> Generator[Dict, None, None]:
        """
        Handle streaming response from Ollama API
        
        Args:
            response: Requests response object
            
        Yields:
            Parsed JSON chunks from the stream
        """
        for line in response.iter_lines():
            if line:
                try:
                    yield json.loads(line.decode('utf-8'))
                except json.JSONDecodeError:
                    continue
    
    def list_models(self) -> Dict:
        """
        List available models on the Ollama instance
        
        Returns:
            Dictionary containing available models
        """
        url = f"{self.base_url}/api/tags"
        response = requests.get(url)
        response.raise_for_status()
        return response.json()
    
    def pull_model(self, model_name: str = None) -> Dict:
        """
        Pull/download a model to the Ollama instance
        
        Args:
            model_name: Name of model to pull (defaults to qwen2.5:3b)
            
        Returns:
            Response dictionary
        """
        if model_name is None:
            model_name = self.model
            
        url = f"{self.base_url}/api/pull"
        payload = {"name": model_name}
        
        response = requests.post(url, json=payload)
        response.raise_for_status()
        return response.json()
    
    def delete_model(self, model_name: str = None) -> Dict:
        """
        Delete a model from the Ollama instance
        
        Args:
            model_name: Name of model to delete (defaults to qwen2.5:3b)
            
        Returns:
            Response dictionary
        """
        if model_name is None:
            model_name = self.model
            
        url = f"{self.base_url}/api/delete"
        payload = {"name": model_name}
        
        response = requests.delete(url, json=payload)
        response.raise_for_status()
        return response.json()

client = OllamaClient()