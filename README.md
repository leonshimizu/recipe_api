# Recipe API

This is a Rails API application for the Recipe Extractor PWA that transforms cooking videos into detailed recipes using AI.

## Setup

1. **Clone the repository and install dependencies:**
   ```bash
   bundle install
   ```

2. **Environment Configuration:**
   ```bash
   cp .env.example .env
   ```
   Then edit `.env` and add your OpenAI API key:
   ```
   OPENAI_API_KEY=your_actual_openai_api_key_here
   ```

3. **Set up the database:**
   ```bash
   rails db:create db:migrate
   ```

4. **Set up Python environment:**
   ```bash
   cd scripts
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   pip install -r requirements.txt
   cd ..
   ```

5. **Start the server:**
   ```bash
   rails server
   ```

## API Endpoints

- `GET /api/v1/recipes` - List all recipes
- `GET /api/v1/recipes/:id` - Get a specific recipe
- `POST /api/v1/recipes` - Extract and save a new recipe
- `DELETE /api/v1/recipes/:id` - Delete a recipe

## Environment Variables

- `OPENAI_API_KEY` - Your OpenAI API key (required)
- `RAILS_ENV` - Rails environment (development/production)
- `DATABASE_URL` - PostgreSQL connection string (production)

## Security

- Never commit the `.env` file to version control
- The `.env.example` file shows the required environment variables
- API keys are redacted in logs for security
