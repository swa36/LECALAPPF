<script setup lang="ts">
import { blogEditorPath, BLOG_PATH } from '~/utils/blog'

/** Кнопки редактора; покупатель их не видит, право проверяет сервер. */
const { articleId, creating } = defineProps<{ articleId?: number, creating?: boolean }>()
const { me } = useAuth()
const { create } = useBlogEditorApi()
const pending = ref(false)
const failed = ref(false)

async function newArticle() {
  if (pending.value) return
  pending.value = true
  failed.value = false
  try {
    await navigateTo(blogEditorPath((await create()).id))
  } catch {
    failed.value = true
  } finally {
    pending.value = false
  }
}
</script>

<template>
  <div v-if="me?.can_edit_articles" class="edit-buttons">
    <v-btn v-if="articleId" :to="blogEditorPath(articleId)" prepend-icon="mdi-pencil-outline" variant="outlined">
      Редактировать
    </v-btn>
    <template v-else>
      <v-btn v-if="!creating" :to="`${BLOG_PATH}editor/`" prepend-icon="mdi-format-list-bulleted" variant="outlined">Мои статьи</v-btn>
      <v-btn prepend-icon="mdi-plus" :loading="pending" @click="newArticle">Новая статья</v-btn>
    </template>
    <p v-if="failed" class="text-error" role="alert">Не удалось создать статью. Попробуйте ещё раз.</p>
  </div>
</template>

<style scoped>
.edit-buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.edit-buttons .v-btn {
  height: 44px;
  border-radius: 10px;
  font-weight: 700;
}

.edit-buttons .v-btn--variant-elevated {
  background: #365edc;
  box-shadow: none;
  color: #fff;
}

.edit-buttons .v-btn--variant-outlined {
  border-color: rgb(var(--v-theme-primary));
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-primary-darken));
}

.edit-buttons p {
  flex-basis: 100%;
}

@media (width < 600px) {
  .edit-buttons {
    width: 100%;
  }

  .edit-buttons .v-btn {
    flex: 1;
    padding-inline: 10px;
  }
}
</style>
