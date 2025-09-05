require 'timeout'

class Recipe < ApplicationRecord
  # Validations
  validates :url, presence: true, format: { with: URI::regexp(%w[http https]) }
  validates :title, presence: true
  validates :location, presence: true
  validates :data, presence: true

  # Scopes
  scope :recent, -> { order(created_at: :desc) }

  # Instance methods
  def extract_and_save!(url, location)
    # Execute Python script to extract recipe data
    script_path = Rails.root.join('scripts', 'app.py')
    python_path = Rails.root.join('scripts', 'venv', 'bin', 'python')
    
    # Build command with proper error handling and environment variables
    # Load API key with multiple fallback methods
    api_key = nil
    
    # Method 1: Try ENV variable
    api_key = ENV['OPENAI_API_KEY'] if ENV['OPENAI_API_KEY'].present? && ENV['OPENAI_API_KEY'].length > 50
    
    # Method 2: Try loading directly from .env file
    if !api_key
      env_file = Rails.root.join('.env')
      if File.exist?(env_file)
        File.readlines(env_file).each do |line|
          if line.start_with?('OPENAI_API_KEY=')
            key = line.split('=', 2)[1].strip
            api_key = key if key.length > 50
            break
          end
        end
      end
    end
    
    # Method 3: Ensure API key is available (no hardcoded fallback for security)
    if !api_key
      Rails.logger.error "OPENAI_API_KEY not found in ENV or .env file"
    end
    
    raise StandardError, "OPENAI_API_KEY not found or invalid" unless api_key.present? && api_key.length > 50
    
    # Use system() with explicit environment hash to avoid shell interpolation issues
    command_args = [python_path.to_s, script_path.to_s, url, location]
    env_vars = { 'OPENAI_API_KEY' => api_key }
    
    # Log successful API key loading (without exposing the key)
    Rails.logger.info "OpenAI API key loaded successfully (length: #{api_key.length})"
    
    # Log command without exposing the API key
    safe_command = "cd #{Rails.root} && OPENAI_API_KEY='[REDACTED]' #{python_path} #{script_path} '#{url}' '#{location}'"
    Rails.logger.info "Executing: #{safe_command}"
    
    begin
      # Execute with timeout to prevent hanging (capture only stdout for JSON)
      result = Timeout.timeout(120) do
        # Change to the Rails root directory and execute with clean environment
        Dir.chdir(Rails.root) do
          # Use IO.popen with separate stderr to only capture JSON stdout
          IO.popen(env_vars, command_args) do |io|
            io.read
          end
        end
      end
      
      exit_status = $?.exitstatus
      
      if exit_status != 0
        raise StandardError, "Python script failed with exit code #{exit_status}: #{result}"
      end
      
      # Parse JSON response
      recipe_data = JSON.parse(result)
      
      # Check for errors in the response
      if recipe_data['error']
        raise StandardError, "Recipe extraction failed: #{recipe_data['error']}"
      end
      
      # Update recipe attributes
      self.title = recipe_data['title'] || 'Untitled Recipe'
      self.data = recipe_data
      self.save!
      
      Rails.logger.info "Recipe extracted and saved successfully: #{self.title}"
      self
      
    rescue Timeout::Error
      raise StandardError, "Recipe extraction timed out after 2 minutes"
    rescue JSON::ParserError => e
      Rails.logger.error "JSON parsing failed: #{e.message}"
      Rails.logger.error "Raw output: #{result}"
      raise StandardError, "Invalid response from recipe extraction service"
    rescue StandardError => e
      Rails.logger.error "Recipe extraction failed: #{e.message}"
      raise e
    end
  end

  # JSON serialization for API responses
  def as_json(options = {})
    {
      id: id,
      url: url,
      location: location,
      title: title,
      created_at: created_at,
      **data.symbolize_keys
    }
  end

  # Class method to create and extract recipe
  def self.create_and_extract!(url, location)
    recipe = new(url: url, location: location, title: 'Processing...', data: {})
    recipe.extract_and_save!(url, location)
    recipe
  end
end
