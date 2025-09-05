class Api::V1::RecipesController < ApplicationController
  before_action :set_recipe, only: [:show, :destroy]

  # GET /api/v1/recipes
  def index
    @recipes = Recipe.recent.limit(50)
    render json: @recipes
  end

  # GET /api/v1/recipes/:id
  def show
    render json: @recipe
  end

  # DELETE /api/v1/recipes/:id
  def destroy
    @recipe.destroy
    head :no_content
  rescue ActiveRecord::RecordNotFound
    render json: { error: 'Recipe not found' }, status: :not_found
  end

  # POST /api/v1/recipes
  def create
    begin
      # Validate required parameters
      unless params[:url].present? && params[:location].present?
        return render json: { 
          error: 'Missing required parameters: url and location are required' 
        }, status: :bad_request
      end

      # Validate URL format
      begin
        uri = URI.parse(params[:url])
        unless uri.is_a?(URI::HTTP) || uri.is_a?(URI::HTTPS)
          return render json: { 
            error: 'Invalid URL format: must be a valid HTTP or HTTPS URL' 
          }, status: :bad_request
        end
      rescue URI::InvalidURIError
        return render json: { 
          error: 'Invalid URL format: must be a valid HTTP or HTTPS URL' 
        }, status: :bad_request
      end

      # Check if recipe already exists for this URL
      existing_recipe = Recipe.find_by(url: params[:url])
      if existing_recipe
        return render json: existing_recipe, status: :ok
      end

      # Create and extract recipe
      @recipe = Recipe.create_and_extract!(params[:url], params[:location])
      
      render json: @recipe, status: :created

    rescue Timeout::Error
      render json: { 
        error: 'Recipe extraction timed out. The video may be too long or the service is busy. Please try again later.' 
      }, status: :request_timeout

    rescue StandardError => e
      # Log the full error for debugging
      Rails.logger.error "Recipe creation failed: #{e.message}"
      Rails.logger.error e.backtrace.join("\n")

      # Return user-friendly error messages based on error type
      error_message = case e.message
      when /No description found/
        'This video does not contain recipe information or the description is not accessible.'
      when /Invalid URL/
        'The provided URL is not valid or accessible.'
      when /Network timeout/, /download failed/
        'Unable to access the video. Please check the URL and try again.'
      when /AI API failures/, /GPT processing failed/
        'Recipe extraction service is temporarily unavailable. Please try again later.'
      when /Python script execution errors/
        'Internal processing error. Please try again later.'
      when /Database connection failures/
        'Database temporarily unavailable. Please try again later.'
      when /Malformed video content/
        'The video content could not be processed. Please try a different video.'
      else
        'An unexpected error occurred while processing the recipe. Please try again later.'
      end

      render json: { error: error_message }, status: :unprocessable_entity
    end
  end

  private

  def set_recipe
    @recipe = Recipe.find(params[:id])
  rescue ActiveRecord::RecordNotFound
    render json: { error: 'Recipe not found' }, status: :not_found
  end

  def recipe_params
    params.require(:recipe).permit(:url, :location)
  end
end
