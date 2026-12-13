import {test,expect} from '@playwright/test';
test('Ведущий создаёт игру, участник отвечает, история сохраняется',async({browser,page,baseURL})=>{
 await page.goto('/');
 await page.getByRole('button',{name:'Регистрация',exact:true}).click();
 await page.getByPlaceholder('Введите логин').fill('host'+Date.now());
 await page.getByPlaceholder('Введите пароль').fill('password123');
 await page.getByRole('button',{name:'Создать аккаунт'}).click();
 await page.getByRole('button',{name:'+ Создать викторину'}).click();
 await page.getByLabel('Название викторины').fill('Проверочный квиз');
 await page.getByLabel('Вопрос 1',{exact:true}).fill('2 + 2?');
 await page.getByLabel('Вариант 1',{exact:true}).fill('4');
 await page.getByLabel('Вариант 2',{exact:true}).fill('5');
 await page.getByLabel('Правильный вариант 1',{exact:true}).check();
 await page.getByLabel('Тайминг',{exact:true}).uncheck();
 await page.getByRole('button',{name:'Опубликовать',exact:true}).click();
 await page.getByRole('button',{name:'Запустить',exact:true}).click();
 const code=await page.locator('.room-code').textContent();
 const context=await browser.newContext();
 try{
 const guest=await context.newPage();await guest.goto(`${baseURL}/?join=${code}`);
 await guest.getByLabel('Имя участника').fill('Игрок');await guest.getByRole('button',{name:'Войти',exact:true}).last().click();
 await expect(page.getByText('Участники: 1')).toBeVisible({timeout:15000});
 await page.getByRole('button',{name:'Начать игру'}).click();
 await expect(guest.getByRole('heading',{name:'2 + 2?'})).toBeVisible({timeout:15000});
 await guest.locator('.answer').first().click();await guest.getByRole('button',{name:'Отправить ответ'}).click();
 await expect(guest.getByText('Ответ принят.',{exact:false})).toBeVisible();
 await page.getByRole('button',{name:'Показать правильный ответ'}).click();
 await expect(guest.getByText('Баллы: 1000',{exact:false})).toBeVisible({timeout:15000});
 await page.getByRole('button',{name:'Итоги',exact:true}).click();
 await expect(guest.getByRole('heading',{name:'Завершена',exact:true})).toBeVisible({timeout:15000});
 await page.getByRole('button',{name:'К моим викторинам',exact:false}).click();
 await page.getByRole('button',{name:'История игр',exact:false}).click();
 await expect(page.getByText('Проверочный квиз',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Отчёт',exact:true}).click();
 await expect(page.getByText('Правильные ответы: 4')).toBeVisible();
 }finally{await context.close()}
});
