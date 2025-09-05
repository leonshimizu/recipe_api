class CreateRecipes < ActiveRecord::Migration[8.0]
  def change
    create_table :recipes do |t|
      t.string :url
      t.string :location
      t.string :title
      t.jsonb :data

      t.timestamps
    end
  end
end
